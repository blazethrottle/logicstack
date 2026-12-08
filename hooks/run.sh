# Starts hooks/gate.py with the first Python 3.9 or later on PATH: macOS has only python3, Windows often only python
# or py. Each candidate first runs a one-line program, because on Windows a name on PATH can be the Store alias, which
# runs nothing. That probe reads no input, so the hook's JSON on stdin still reaches gate.py.
# Shell builtins only: this file must run with nothing but the Python candidates on PATH.
case $0 in
  */*) gate="${0%/*}/gate.py" ;;
  *) gate=gate.py ;;
esac
for py in python3 python "py -3"; do
  # $py is unquoted on purpose: "py -3" is a program and its first argument.
  if command -v ${py%% *} >/dev/null 2>&1 &&
     $py -S -c "import sys; sys.exit(sys.version_info < (3, 9))" </dev/null >/dev/null 2>&1; then
    exec $py "$gate" "$@"
  fi
done
msg="logicstack: no Python 3.9 or later was found as python3, python or py -3, so the logicstack hooks cannot run and no gate is enforced. Install Python 3 and start a new session."
if [ "$1" = session-start ]; then
  printf '{"systemMessage": "%s", "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "%s"}}\n' "$msg" "$msg"
  exit 0
fi
printf '%s\n' "$msg" >&2
exit 1
