BREW ?= $(shell brew --prefix 2>/dev/null || echo /opt/homebrew)
CC = clang
CFLAGS = -fobjc-arc -O2 -Wall -Wextra -I$(BREW)/include
LDFLAGS = -framework Foundation -framework AudioToolbox -L$(BREW)/lib -lopus

BIN = bin/siritts

all: $(BIN)

$(BIN): src/siritts.m
	@mkdir -p bin
	$(CC) $(CFLAGS) $< -o $@ $(LDFLAGS)

# Build, then serve the HTTP API on TTS_PORT (default 8790).
run: $(BIN)
	python3 server/app.py

clean:
	rm -f $(BIN)

.PHONY: all run clean
