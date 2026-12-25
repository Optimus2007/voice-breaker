#!/usr/bin/env bash
# Fails if a confidential name or an API key is about to become public.
#
# The confidential strings are not written here, because this file is public.
# They are read from .confidential-patterns (git-ignored, one basic regex per
# line) and from TTS_MODEL in .env.
#
#   scripts/check_secrets.sh            check tracked and staged files
#   scripts/check_secrets.sh --strict   also fail if there are no patterns to check
#   scripts/check_secrets.sh --message FILE   check a commit message
set -uo pipefail
cd "$(git rev-parse --show-toplevel)" || exit 2

strict=0
message=""
while [ $# -gt 0 ]; do
  case "$1" in
    --strict) strict=1 ;;
    --message) message="$2"; strict=1; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

env_value() {
  [ -f .env ] || return 0
  sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" .env | tail -1 |
    sed -e 's/[[:space:]]*$//' -e "s/^[\"']//" -e "s/[\"']\$//"
}

names="$(mktemp)"; key="$(mktemp)"
trap 'rm -f "$names" "$key"' EXIT
[ -f .confidential-patterns ] && grep -v '^[[:space:]]*$' .confidential-patterns > "$names"
env_value TTS_MODEL | grep . >> "$names"
env_value SARVAM_API_KEY | grep . > "$key"

failed=0
report() { echo "check_secrets: $1" >&2; failed=1; }

if [ ! -s "$names" ]; then
  if [ "$strict" = 1 ]; then
    report ".confidential-patterns is missing, so names cannot be checked"
  else
    echo "check_secrets: no .confidential-patterns file; checking for API keys only" >&2
  fi
fi

if [ -n "$message" ]; then
  [ -s "$names" ] && grep -q -i -f "$names" "$message" &&
    report "the commit message contains a confidential name"
  [ -s "$key" ] && grep -q -F -f "$key" "$message" &&
    report "the commit message contains the API key"
  exit "$failed"
fi

# Only file names are printed, so a match is never copied into a log.
if [ -s "$names" ]; then
  hits="$(git grep -l -i -f "$names"; git grep --cached -l -i -f "$names"
          git ls-files | grep -i -f "$names")"
  [ -n "$hits" ] && report "confidential name found in: $(echo "$hits" | sort -u | tr '\n' ' ')"
fi

if [ -s "$key" ]; then
  hits="$(git grep -l -F -f "$key"; git grep --cached -l -F -f "$key")"
  [ -n "$hits" ] && report "the API key is in: $(echo "$hits" | sort -u | tr '\n' ' ')"
fi

key_like='sk[_-][A-Za-z0-9_-]{16,}|(api|subscription)[_-]?key["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"']?[A-Za-z0-9_-]{20,}'
hits="$(git grep --cached -l -i -E -e "$key_like")"
[ -n "$hits" ] && report "something that looks like an API key is in: $(echo "$hits" | tr '\n' ' ')"

for path in .env .confidential-patterns; do
  git ls-files --error-unmatch "$path" >/dev/null 2>&1 && report "$path is tracked by git"
done

[ "$failed" = 0 ] && echo "check_secrets: ok"
exit "$failed"
