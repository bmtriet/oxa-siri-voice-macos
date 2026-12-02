// siritts — synthesize speech with the macOS Siri voices (SiriTTSService daemon).
//
// The public `say(1)` / AVSpeechSynthesizer APIs cannot address Siri voices.
// This tool loads Apple's private SiriTTSService framework, asks the
// com.apple.sirittsd daemon for a voice, streams Opus/PCM audio back and writes
// a WAV file (optionally MP3 through ffmpeg/lame).
//
// Build: see Makefile (`make`).

#import <Foundation/Foundation.h>
#import <objc/runtime.h>
#import <objc/message.h>
#import <dlfcn.h>
#import <AudioToolbox/AudioToolbox.h>
#import <opus/opus.h>

static const char *kFramework = "/System/Library/PrivateFrameworks/SiriTTSService.framework/SiriTTSService";
static const char *kVoiceMap = "/System/Library/PrivateFrameworks/SiriTTSService.framework/Versions/A/Resources/AssistantVoiceMap.plist";

#pragma mark - runtime helpers

static Class C(NSString *name) { return NSClassFromString(name); }

static id send0(id obj, const char *sel) {
    return ((id (*)(id, SEL))objc_msgSend)(obj, sel_registerName(sel));
}
static void sendv1(id obj, const char *sel, id a) {
    ((void (*)(id, SEL, id))objc_msgSend)(obj, sel_registerName(sel), a);
}
static void sendf1(id obj, const char *sel, float a) {
    ((void (*)(id, SEL, float))objc_msgSend)(obj, sel_registerName(sel), a);
}
static AudioStreamBasicDescription sendASBD(id obj, const char *sel) {
    return ((AudioStreamBasicDescription (*)(id, SEL))objc_msgSend)(obj, sel_registerName(sel));
}

static BOOL waitFlag(BOOL *flag, NSTimeInterval timeout) {
    NSDate *limit = [NSDate dateWithTimeIntervalSinceNow:timeout];
    while (!*flag && [limit timeIntervalSinceNow] > 0) {
        @autoreleasepool {
            [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode
                                     beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.02]];
        }
    }
    return *flag;
}

#pragma mark - preferences / voice presets

static NSDictionary *siriOutputVoice(void) {
    CFPropertyListRef v = CFPreferencesCopyAppValue(CFSTR("Output Voice"),
                                                    CFSTR("com.apple.assistant.backedup"));
    if (v && CFGetTypeID(v) == CFDictionaryGetTypeID()) {
        NSDictionary *d = (__bridge_transfer NSDictionary *)v;
        return d;
    }
    if (v) CFRelease(v);
    return nil;
}

static NSString *stripContext(NSString *lang) {
    NSRange r = [lang rangeOfString:@"-u-sd-"];
    return r.location == NSNotFound ? lang : [lang substringToIndex:r.location];
}

// Map a friendly "Siri Voice 3" label to the concrete voice name for a language.
static NSDictionary *voicePresetForLabel(NSString *label, NSString *language) {
    if (![label.lowercaseString hasPrefix:@"siri voice "]) return nil;
    NSInteger wanted = [[label substringFromIndex:11] integerValue];
    if (wanted < 1) return nil;
    NSDictionary *map = [NSDictionary dictionaryWithContentsOfFile:@(kVoiceMap)];
    NSString *base = stripContext(language);
    // Prefer the exact Siri locale, then the base language, then any member of the family.
    NSMutableArray<NSString *> *keys = [NSMutableArray array];
    for (NSString *key in @[language, base]) {
        if (map[key] && ![keys containsObject:key]) [keys addObject:key];
    }
    for (NSString *key in map) {
        if ([stripContext(key) isEqualToString:base] && ![keys containsObject:key]) [keys addObject:key];
    }
    for (NSString *key in keys) {
        for (NSDictionary *entry in map[key]) {
            if ([entry[@"order"] integerValue] == wanted) {
                return @{ @"language": key, @"name": entry[@"name"] };
            }
        }
    }
    return nil;
}

static NSString *downloadedLanguageForVoice(id session, NSString *name) {
    __block id list = nil;
    __block BOOL done = NO;
    ((void (*)(id, SEL, id, id))objc_msgSend)(session, sel_registerName("downloadedVoicesMatching:reply:"),
                                              nil, ^(id r, id e) { (void)e; list = r; done = YES; });
    if (!waitFlag(&done, 10)) return nil;
    for (id v in list) {
        if ([[send0(v, "name") lowercaseString] isEqualToString:name.lowercaseString]) {
            return send0(v, "language");
        }
    }
    return nil;
}

#pragma mark - synthesis

typedef struct {
    const char *text;
    const char *textFile;
    const char *voice;
    const char *language;
    const char *out;
    const char *format;   // wav | mp3
    float speed;
    float pitch;
    float volume;
    BOOL listVoices;
    BOOL json;
    BOOL keepSlashes;
} Options;

static NSMutableData *gPacketData;
static NSMutableArray<NSNumber *> *gPacketSizes;
static NSLock *gPacketLock;
static AudioStreamBasicDescription gFormat;
static int gChunks;

static void appendChunk(id audio) {
    NSData *data = send0(audio, "audioData");
    NSData *descs = send0(audio, "packetDescriptions");
    NSInteger count = ((NSInteger (*)(id, SEL))objc_msgSend)(audio, sel_registerName("packetCount"));
    AudioStreamBasicDescription asbd = sendASBD(audio, "asbd");

    [gPacketLock lock];
    if (gFormat.mSampleRate == 0) gFormat = asbd;
    gChunks++;

    if ([data length] == 0) { [gPacketLock unlock]; return; }

    // Opus chunks carry AudioStreamPacketDescription entries (16 bytes each).
    if (descs.length == (NSUInteger)count * 16 && count > 0) {
        const uint8_t *d = data.bytes;
        const uint8_t *p = descs.bytes;
        for (NSInteger i = 0; i < count; i++) {
            int64_t start = 0; uint32_t frames = 0, size = 0;
            memcpy(&start, p + i * 16, 8);
            memcpy(&frames, p + i * 16 + 8, 4);
            memcpy(&size, p + i * 16 + 12, 4);
            if (start >= 0 && size > 0 && (NSUInteger)(start + size) <= data.length) {
                [gPacketData appendBytes:d + start length:size];
                [gPacketSizes addObject:@(size)];
            }
        }
    } else {
        // PCM (or unframed) payload: keep it as a single "packet".
        [gPacketData appendData:data];
        [gPacketSizes addObject:@(data.length)];
    }
    [gPacketLock unlock];
}

static BOOL fourCC(AudioStreamBasicDescription a, const char *code) {
    uint32_t v = ((uint32_t)(uint8_t)code[0] << 24) | ((uint32_t)(uint8_t)code[1] << 16) |
                 ((uint32_t)(uint8_t)code[2] << 8) | (uint32_t)(uint8_t)code[3];
    return a.mFormatID == v;
}

static void appendInt16(NSMutableData *out, int16_t v) { [out appendBytes:&v length:2]; }

// Convert float32 samples to signed 16-bit.
static void appendFloat32AsInt16(NSMutableData *out, const float *src, NSUInteger n) {
    for (NSUInteger i = 0; i < n; i++) {
        float v = src[i];
        if (v > 1.f) v = 1.f; else if (v < -1.f) v = -1.f;
        appendInt16(out, (int16_t)lrintf(v * 32767.f));
    }
}

static NSData *decodeAudio(NSData *packets, NSArray<NSNumber *> *sizes,
                           AudioStreamBasicDescription fmt, NSError **error) {
    NSMutableData *pcm = [NSMutableData data];
    if ([packets length] == 0) return pcm;

    if (fourCC(fmt, "opus")) {
        int err = 0;
        int channels = fmt.mChannelsPerFrame ?: 1;
        OpusDecoder *dec = opus_decoder_create(48000, channels, &err);
        if (err != OPUS_OK || !dec) {
            if (error) *error = [NSError errorWithDomain:@"siritts" code:1 userInfo:@{NSLocalizedDescriptionKey: @"cannot create opus decoder"}];
            return nil;
        }
        const uint8_t *base = packets.bytes;
        NSUInteger offset = 0;
        int16_t *buf = malloc(sizeof(int16_t) * 5760 * 2);
        for (NSNumber *n in sizes) {
            NSUInteger len = n.unsignedIntegerValue;
            int samples = opus_decode(dec, base + offset, (opus_int32)len, buf, 5760, 0);
            if (samples > 0) [pcm appendBytes:buf length:(NSUInteger)samples * channels * 2];
            offset += len;
        }
        free(buf);
        opus_decoder_destroy(dec);
        return pcm;
    }

    if (fourCC(fmt, "lpcm")) {
        BOOL isFloat = (fmt.mFormatFlags & kAudioFormatFlagIsFloat) != 0;
        uint32_t bits = fmt.mBitsPerChannel ?: 16;
        if (isFloat && bits == 32) {
            appendFloat32AsInt16(pcm, packets.bytes, packets.length / 4);
        } else if (bits == 16) {
            [pcm appendData:packets];
        } else if (bits == 32) {
            const int32_t *src = packets.bytes;
            for (NSUInteger i = 0; i < packets.length / 4; i++) appendInt16(pcm, (int16_t)(src[i] >> 16));
        } else {
            if (error) *error = [NSError errorWithDomain:@"siritts" code:2 userInfo:@{NSLocalizedDescriptionKey: [NSString stringWithFormat:@"unsupported PCM depth: %u", bits]}];
            return nil;
        }
        return pcm;
    }

    if (error) *error = [NSError errorWithDomain:@"siritts" code:3
                                           userInfo:@{NSLocalizedDescriptionKey: [NSString stringWithFormat:@"unsupported audio format 0x%08x", fmt.mFormatID]}];
    return nil;
}

static BOOL writeWav(NSData *pcm, uint32_t sampleRate, uint32_t channels, NSString *path, NSError **error) {
    AudioStreamBasicDescription out = {0};
    out.mSampleRate = sampleRate;
    out.mFormatID = kAudioFormatLinearPCM;
    out.mFormatFlags = kAudioFormatFlagIsSignedInteger | kAudioFormatFlagIsPacked;
    out.mBitsPerChannel = 16;
    out.mChannelsPerFrame = channels;
    out.mFramesPerPacket = 1;
    out.mBytesPerFrame = 2 * channels;
    out.mBytesPerPacket = 2 * channels;

    AudioFileID file = NULL;
    OSStatus st = AudioFileCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:path],
                                         kAudioFileWAVEType, &out, kAudioFileFlags_EraseFile, &file);
    if (st != noErr) {
        if (error) *error = [NSError errorWithDomain:@"siritts" code:4 userInfo:@{NSLocalizedDescriptionKey: [NSString stringWithFormat:@"AudioFileCreate failed: %d", (int)st]}];
        return NO;
    }
    UInt32 n = (UInt32)pcm.length;
    st = AudioFileWriteBytes(file, false, 0, &n, pcm.bytes);
    AudioFileClose(file);
    if (st != noErr) {
        if (error) *error = [NSError errorWithDomain:@"siritts" code:5 userInfo:@{NSLocalizedDescriptionKey: [NSString stringWithFormat:@"AudioFileWrite failed: %d", (int)st]}];
        return NO;
    }
    return YES;
}

static NSString *findTool(NSString *name) {
    NSMutableArray<NSString *> *dirs = [NSMutableArray array];
    NSString *path = [NSString stringWithFormat:@"/opt/homebrew/bin:/usr/local/bin:%@",
                      [[NSProcessInfo processInfo] environment][@"PATH"] ?: @"/usr/bin:/bin"];
    [dirs addObjectsFromArray:[path componentsSeparatedByString:@":"]];
    NSFileManager *fm = [NSFileManager defaultManager];
    for (NSString *dir in dirs) {
        NSString *candidate = [dir stringByAppendingPathComponent:name];
        if ([fm isExecutableFileAtPath:candidate]) return candidate;
    }
    return nil;
}

static NSString *atempoFilter(double speed) {
    NSMutableArray<NSString *> *parts = [NSMutableArray array];
    double s = speed;
    while (s > 2.0 + 1e-9) { [parts addObject:@"atempo=2.0"]; s /= 2.0; }
    while (s < 0.5 - 1e-9) { [parts addObject:@"atempo=0.5"]; s /= 0.5; }
    if (fabs(s - 1.0) > 1e-3) [parts addObject:[NSString stringWithFormat:@"atempo=%.4f", s]];
    return parts.count ? [parts componentsJoinedByString:@","] : nil;
}

static double probeDuration(NSString *path, double fallback) {
    NSString *tool = findTool(@"ffprobe");
    if (!tool) return fallback;
    NSTask *task = [NSTask new];
    task.launchPath = tool;
    task.arguments = @[ @"-v", @"error", @"-show_entries", @"format=duration",
                        @"-of", @"default=nw=1:nk=1", path ];
    NSPipe *pipe = [NSPipe pipe];
    task.standardOutput = pipe;
    task.standardError = [NSPipe pipe];
    @try {
        [task launch];
        [task waitUntilExit];
    } @catch (NSException *e) {
        return fallback;
    }
    NSData *data = [[pipe fileHandleForReading] readDataToEndOfFile];
    NSString *text = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    double value = text.doubleValue;
    return value > 0 ? value : fallback;
}

static int runExternal(NSString *tool, NSArray<NSString *> *args) {
    NSTask *task = [NSTask new];
    task.launchPath = tool;
    task.arguments = args;
    @try {
        [task launch];
        [task waitUntilExit];
        return task.terminationStatus;
    } @catch (NSException *e) {
        fprintf(stderr, "siritts: cannot run %s: %s\n", tool.UTF8String, e.reason.UTF8String);
        return -1;
    }
}

#pragma mark - text cleanup

// Siri reads "/" as "slash" (paths, dates, URLs). Drop it unless asked not to.
static NSString *sanitizeText(NSString *text) {
    NSMutableString *s = [text mutableCopy];
    for (NSString *slash in @[@"/", @"\uFF0F", @"\u2044", @"\u2215"]) {
        [s replaceOccurrencesOfString:slash withString:@" " options:0 range:NSMakeRange(0, s.length)];
    }
    NSRegularExpression *spaces = [NSRegularExpression regularExpressionWithPattern:@"[\t ]{2,}" options:0 error:nil];
    s = [[spaces stringByReplacingMatchesInString:s options:0 range:NSMakeRange(0, s.length)
                                      withTemplate:@" "] mutableCopy];
    NSRegularExpression *edge = [NSRegularExpression regularExpressionWithPattern:@"^[\\s]+|[\\s]+$" options:0 error:nil];
    s = [[edge stringByReplacingMatchesInString:s options:0 range:NSMakeRange(0, s.length)
                                    withTemplate:@""] mutableCopy];
    return s;
}

#pragma mark - main

static void usage(void) {
    fprintf(stderr,
        "usage: siritts [options]\n"
        "  --text TEXT            text to synthesize (or --text-file PATH, '-' = stdin)\n"
        "  --voice NAME           voice name, e.g. vi-VN-C / 'Siri Voice 3' / Linh\n"
        "  --lang LANG            voice language, default from Siri settings\n"
        "  --out PATH             output file (default: out.wav / out.mp3)\n"
        "  --format wav|mp3       output format (default: wav)\n"
        "  --speed F              playback speed 0.25-4.0, pitch preserved (default 1.0)\n"
        "  --rate F               deprecated alias of --speed\n"
        "  --pitch F              pitch (default 1.0)\n"
        "  --volume F             volume 0..1 (default 1.0)\n"
        "  --list-voices          list downloaded Siri voices\n"
        "  --keep-slashes         keep '/' in the text (filtered by default)\n"
        "  --json                 machine-readable output\n");
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        Options o = {0};
        o.speed = 1.0f;
        o.pitch = 1.0f;
        o.volume = 1.0f;
        o.format = "wav";

        for (int i = 1; i < argc; i++) {
            const char *a = argv[i];
            BOOL hasNext = i + 1 < argc;
            if (!strcmp(a, "--text") && hasNext) o.text = argv[++i];
            else if (!strcmp(a, "--text-file") && hasNext) o.textFile = argv[++i];
            else if (!strcmp(a, "--voice") && hasNext) o.voice = argv[++i];
            else if (!strcmp(a, "--lang") && hasNext) o.language = argv[++i];
            else if (!strcmp(a, "--out") && hasNext) o.out = argv[++i];
            else if (!strcmp(a, "--format") && hasNext) o.format = argv[++i];
            else if (!strcmp(a, "--speed") && hasNext) o.speed = (float)atof(argv[++i]);
            else if (!strcmp(a, "--rate") && hasNext) o.speed = (float)atof(argv[++i]);
            else if (!strcmp(a, "--pitch") && hasNext) o.pitch = (float)atof(argv[++i]);
            else if (!strcmp(a, "--volume") && hasNext) o.volume = (float)atof(argv[++i]);
            else if (!strcmp(a, "--list-voices")) o.listVoices = YES;
            else if (!strcmp(a, "--json")) o.json = YES;
            else if (!strcmp(a, "--keep-slashes")) o.keepSlashes = YES;
            else if (!strcmp(a, "-h") || !strcmp(a, "--help")) { usage(); return 0; }
            else { fprintf(stderr, "siritts: unknown option %s\n", a); usage(); return 64; }
        }

        void *handle = dlopen(kFramework, RTLD_NOW);
        if (!handle) {
            fprintf(stderr, "siritts: cannot load SiriTTSService: %s\n", dlerror());
            return 69;
        }
        Class voiceClass = C(@"SiriTTSSynthesisVoice");
        Class sessionClass = C(@"SiriTTSDaemonSession");
        Class requestClass = C(@"SiriTTSSynthesisRequest");
        if (!voiceClass || !sessionClass || !requestClass) {
            fprintf(stderr, "siritts: SiriTTSService classes unavailable (macOS too old?)\n");
            return 69;
        }

        // Defaults from the Siri settings.
        NSDictionary *outputVoice = siriOutputVoice();
        NSString *language = o.language ? @(o.language)
                                        : (outputVoice[@"Language"] ?: ([NSLocale preferredLanguages].firstObject ?: @"en-US"));
        NSString *voiceName = o.voice ? @(o.voice) : (outputVoice[@"Name"] ?: @"");

        id session = send0((id)sessionClass, "new");

        if (o.listVoices) {
            __block id list = nil;
            __block BOOL done = NO;
            ((void (*)(id, SEL, id, id))objc_msgSend)(session, sel_registerName("downloadedVoicesMatching:reply:"),
                                                      nil, ^(id r, id e) { (void)e; list = r; done = YES; });
            waitFlag(&done, 10);
            if (o.json) {
                NSMutableArray *items = [NSMutableArray array];
                for (id v in list) {
                    [items addObject:@{ @"name": send0(v, "name") ?: @"",
                                        @"language": send0(v, "language") ?: @"",
                                        @"description": [v description] ?: @"" }];
                }
                NSDictionary *payload = @{ @"default": @{ @"name": voiceName ?: @"",
                                                          @"language": language ?: @"" },
                                           @"voices": items };
                NSData *json = [NSJSONSerialization dataWithJSONObject:payload options:NSJSONWritingPrettyPrinted error:nil];
                fwrite(json.bytes, 1, json.length, stdout);
                fputc('\n', stdout);
            } else {
                printf("default: %s / %s\n", language.UTF8String, voiceName.UTF8String);
                for (id v in list) {
                    printf("%s\t%s\n", [send0(v, "name") UTF8String], [send0(v, "language") UTF8String]);
                }
            }
            return 0;
        }

        if (!o.text && !o.textFile) { usage(); return 64; }
        if (o.speed < 0.25f || o.speed > 4.0f) {
            fprintf(stderr, "siritts: speed must be between 0.25 and 4.0\n");
            return 64;
        }

        NSString *text = o.text ? @(o.text) : nil;
        if (!text) {
            if (!strcmp(o.textFile, "-")) {
                NSData *in = [[NSFileHandle fileHandleWithStandardInput] readDataToEndOfFile];
                text = [[NSString alloc] initWithData:in encoding:NSUTF8StringEncoding];
            } else {
                text = [NSString stringWithContentsOfFile:@(o.textFile) encoding:NSUTF8StringEncoding error:nil];
            }
        }
        if (!o.keepSlashes) text = sanitizeText(text);
        if (!text.length) { fprintf(stderr, "siritts: empty text (after filtering '/')\n"); return 64; }

        // Friendly labels such as "Siri Voice 3"; a bare voice name implies its language.
        NSDictionary *preset = voicePresetForLabel(voiceName, language);
        if (preset) { language = preset[@"language"]; voiceName = preset[@"name"]; }
        else if (o.voice && !o.language) {
            NSString *found = downloadedLanguageForVoice(session, voiceName);
            if (found) language = found;
        }

        id valloc = send0((id)voiceClass, "alloc");
        id probe = ((id (*)(id, SEL, id, id))objc_msgSend)(valloc, sel_registerName("initWithLanguage:name:"),
                                                           language, voiceName);
        __block id voice = nil;
        __block BOOL resolved = NO;
        ((void (*)(id, SEL, id, id))objc_msgSend)(session, sel_registerName("getSynthesisVoiceMatching:reply:"),
                                                  probe, ^(id r, id e) { (void)e; voice = r; resolved = YES; });
        if (!waitFlag(&resolved, 10) || !voice) {
            fprintf(stderr, "siritts: cannot resolve voice %s (%s)\n", voiceName.UTF8String, language.UTF8String);
            return 3;
        }
        NSString *resolvedName = send0(voice, "name");
        if (voiceName.length && ![resolvedName.lowercaseString isEqualToString:voiceName.lowercaseString]) {
            fprintf(stderr, "siritts: voice '%s' is not installed (closest: %s / %s)\n"
                            "         run `siritts --list-voices`\n",
                    voiceName.UTF8String, resolvedName.UTF8String, language.UTF8String);
            return 3;
        }

        id ralloc = send0((id)requestClass, "alloc");
        id request = ((id (*)(id, SEL, id, id))objc_msgSend)(ralloc, sel_registerName("initWithText:voice:"),
                                                             text, voice);
        if (o.pitch != 1.0f) sendf1(request, "setPitch:", o.pitch);
        sendf1(request, "setVolume:", o.volume);

        gPacketData = [NSMutableData data];
        gPacketSizes = [NSMutableArray array];
        gPacketLock = [NSLock new];
        gChunks = 0;

        sendv1(request, "setDidGenerateAudio:", ^(__unsafe_unretained id audio) {
            if (audio) appendChunk(audio);
        });

        __block NSError *synthError = nil;
        __block BOOL finished = NO;
        ((void (*)(id, SEL, id, id))objc_msgSend)(session, sel_registerName("synthesizeWithRequest:didFinish:"),
                                                  request, ^(id e) { synthError = e; finished = YES; });
        NSTimeInterval budget = 30.0 + text.length / 40.0;
        if (!waitFlag(&finished, budget)) {
            fprintf(stderr, "siritts: synthesis timed out\n");
            return 5;
        }
        if (synthError) {
            fprintf(stderr, "siritts: synthesis failed: %s\n", [[synthError description] UTF8String]);
            return 5;
        }
        if (gPacketData.length == 0) {
            fprintf(stderr, "siritts: daemon returned no audio\n");
            return 5;
        }

        NSError *decodeError = nil;
        NSData *pcm = decodeAudio(gPacketData, gPacketSizes, gFormat, &decodeError);
        if (!pcm.length) {
            fprintf(stderr, "siritts: decode failed: %s\n", [[decodeError description] UTF8String]);
            return 5;
        }

        uint32_t sampleRate = (uint32_t)(gFormat.mSampleRate ?: 48000);
        uint32_t channels = gFormat.mChannelsPerFrame ?: 1;
        NSString *format = @(o.format);
        BOOL wantMp3 = [format isEqualToString:@"mp3"];
        double speed = o.speed;
        NSString *af = atempoFilter(speed);
        if (af && !findTool(@"ffmpeg")) {
            fprintf(stderr, "siritts: speed != 1.0 requires ffmpeg (brew install ffmpeg)\n");
            return 5;
        }

        NSString *outPath = o.out ? @(o.out) : (wantMp3 ? @"out.mp3" : @"out.wav");
        NSString *wavPath = wantMp3 ? [NSTemporaryDirectory() stringByAppendingPathComponent:
                                       [NSString stringWithFormat:@"siritts-%d.wav", getpid()]] : outPath;

        if (!writeWav(pcm, sampleRate, channels, wavPath, &decodeError)) {
            fprintf(stderr, "siritts: write failed: %s\n", [[decodeError description] UTF8String]);
            return 5;
        }

        if (wantMp3) {
            NSString *ffmpeg = findTool(@"ffmpeg");
            NSString *lame = findTool(@"lame");
            int status = -1;
            if (ffmpeg) {
                NSMutableArray *args = [@[ @"-hide_banner", @"-loglevel", @"error", @"-y", @"-i", wavPath ] mutableCopy];
                if (af) [args addObjectsFromArray:@[ @"-filter:a", af ]];
                [args addObjectsFromArray:@[ @"-codec:a", @"libmp3lame", @"-b:a", @"128k", @"-ar", @"44100", outPath ]];
                status = runExternal(ffmpeg, args);
            }
            if (status != 0 && lame && !af) {
                [[NSFileManager defaultManager] removeItemAtPath:outPath error:nil];
                status = runExternal(lame, @[ @"--quiet", @"-b", @"128", wavPath, outPath ]);
            }
            [[NSFileManager defaultManager] removeItemAtPath:wavPath error:nil];
            if (status != 0) {
                fprintf(stderr, "siritts: mp3 encoding failed (install ffmpeg: brew install ffmpeg)\n");
                return 5;
            }
        } else if (af) {
            NSString *tmp = [wavPath stringByAppendingString:@".speed.wav"];
            int status = runExternal(findTool(@"ffmpeg"),
                                     @[ @"-hide_banner", @"-loglevel", @"error", @"-y", @"-i", wavPath,
                                        @"-filter:a", af, @"-c:a", @"pcm_s16le",
                                        @"-ar", [NSString stringWithFormat:@"%u", sampleRate],
                                        @"-ac", [NSString stringWithFormat:@"%u", channels], tmp ]);
            if (status != 0 || ![[NSFileManager defaultManager] fileExistsAtPath:tmp]) {
                fprintf(stderr, "siritts: speed post-processing failed\n");
                return 5;
            }
            [[NSFileManager defaultManager] removeItemAtPath:wavPath error:nil];
            [[NSFileManager defaultManager] moveItemAtPath:tmp toPath:wavPath error:nil];
        }

        double baseDuration = (double)pcm.length / (2.0 * channels * sampleRate);
        double duration = probeDuration(outPath, af ? baseDuration / speed : baseDuration);
        if (o.json) {
            NSDictionary *info = @{ @"file": outPath,
                                    @"voice": resolvedName ?: @"",
                                    @"language": language ?: @"",
                                    @"sampleRate": @(sampleRate),
                                    @"duration": @(duration),
                                    @"speed": @(o.speed),
                                    @"chunks": @(gChunks),
                                    @"chars": @(text.length) };
            NSData *json = [NSJSONSerialization dataWithJSONObject:info options:0 error:nil];
            fwrite(json.bytes, 1, json.length, stdout);
            fputc('\n', stdout);
        } else {
            printf("%s\t%.2fs\t%s/%s\n", outPath.UTF8String, duration, resolvedName.UTF8String, language.UTF8String);
        }
        return 0;
    }
}
