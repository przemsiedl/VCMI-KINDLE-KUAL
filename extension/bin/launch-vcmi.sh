#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
base=$PWD
export HOME="$base/profile" XDG_CONFIG_HOME="$base/profile/config" XDG_DATA_HOME="$base/profile/data" XDG_CACHE_HOME="$base/profile/cache" XDG_DATA_DIRS="$base/share"
export PYTHONHOME="$base/python" PYTHONPATH="$base/python/pil" PYTHONDONTWRITEBYTECODE=1
export SDL_AUDIODRIVER=dummy KINDLE_HEROES_ROTATE=1 KINDLE_HEROES_SCALE=1 KINDLE_HEROES_MEMTEST=0
export KINDLE_HEROES_EINK='' KINDLE_HEROES_POWER=0 KINDLE_HEROES_GL16_FAST=0 KINDLE_TEST_DURATION=55
export KINDLE_HOST_PLAY=0 KINDLE_HEROES_INPUT_TRACE=0
unset LD_LIBRARY_PATH LD_PRELOAD
ulimit -c 0
if [ "$#" -gt 0 ] && [ "$1" = smoke ]; then
    export KINDLE_TEST_EMULATOR="$2" DISPLAY=:96
    if [ "$#" -gt 2 ] && [ "$3" = play ]; then
        export KINDLE_HOST_PLAY=1 KINDLE_TEST_DURATION=55
    fi
    exec >"$base/vcmi-smoke.log" 2>&1
else
    unset KINDLE_TEST_EMULATOR
    export DISPLAY=:0
    if [ "$#" -gt 0 ] && [ "$1" = play ]; then
        export KINDLE_HOST_PLAY=1 KINDLE_TEST_DURATION=0 KINDLE_HEROES_POWER=1
        if [ "$#" -gt 1 ]; then
            case "$2" in
                static|slow) export KINDLE_HEROES_EINK="$2" ;;
                *) exit 2 ;;
            esac
        fi
        exec >"$base/vcmi.log" 2>&1
    else
        exec >"$base/vcmi-startup.log" 2>&1
    fi
fi
if [ "$KINDLE_HOST_PLAY" = 1 ]; then
    profile=""
    if [ "$#" -gt 1 ] && [ "$1" = play ]; then
        profile=$2
    elif [ "$#" -gt 3 ] && [ "$1" = smoke ]; then
        profile=$4
    fi
    case "$profile" in
      static|slow)
        export KINDLE_HEROES_EINK="$profile" XDG_CONFIG_HOME="$base/profile/config-$profile"
        if [ "$1" = play ]; then
            export KINDLE_HEROES_GL16_FAST=1
        fi
        mkdir -p "$XDG_CONFIG_HOME/vcmi"
        if ! [ -f "$XDG_CONFIG_HOME/vcmi/settings.json" ]; then
            cp "$base/setup/eink/settings-$profile.json" "$XDG_CONFIG_HOME/vcmi/settings.json"
        fi
        ;;
      "")
        mkdir -p "$XDG_CONFIG_HOME/vcmi"
        if ! [ -f "$XDG_CONFIG_HOME/vcmi/settings.json" ]; then
            cp "$base/setup/settings-standard.json" "$XDG_CONFIG_HOME/vcmi/settings.json"
        fi
        ;;
      *) exit 2 ;;
    esac
fi
printf 'HEROES_HOST_XVFB_START\n'
date
uname -srm
grep -E '^(MemAvailable|SwapFree):' /proc/meminfo
"$base/bin/python-host" -s "$base/bin/vcmi-launcher.py"
printf 'HEROES_HOST_XVFB_DONE\n'
