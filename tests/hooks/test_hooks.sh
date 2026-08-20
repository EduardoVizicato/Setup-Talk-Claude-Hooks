#!/bin/bash
# Standalone test harness for every hook script. Pipes JSON on stdin,
# asserts the exit code and (where relevant) a substring of the JSON shape.
# Run from the repo root: tests/hooks/test_hooks.sh
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export CLAUDE_PROJECT_DIR="$ROOT"
HOOKS="$ROOT/.claude/hooks"

pass=0
fail=0

# check <name> <script> <stdin-json> <expected-exit> [expected-substring]
check() {
  local name="$1" script="$2" input="$3" expected_exit="$4" expected_sub="${5:-}"
  local out
  out="$(printf '%s' "$input" | py "$HOOKS/$script" 2>&1)"
  local code=$?
  if [ "$code" != "$expected_exit" ]; then
    echo "FAIL [$name]: expected exit $expected_exit, got $code"
    echo "  output: $out"
    fail=$((fail+1))
    return
  fi
  if [ -n "$expected_sub" ] && [[ "$out" != *"$expected_sub"* ]]; then
    echo "FAIL [$name]: expected output to contain '$expected_sub'"
    echo "  output: $out"
    fail=$((fail+1))
    return
  fi
  echo "PASS [$name]"
  pass=$((pass+1))
}

echo "== H1 session_start =="
check "H1 startup" "session_start.py" '{"session_start_reason":"startup"}' 0 "hookSpecificOutput"

echo "== H2 prompt_context =="
check "H2 clean prompt" "prompt_context.py" '{"prompt":"add an endpoint"}' 0 "hookSpecificOutput"
check "H2 secret prompt" "prompt_context.py" '{"prompt":"Password=Hunter2;Server=x;User Id=sa;"}' 2 "BLOCKED"

echo "== H3 block_destructive =="
check "H3 rm -rf" "block_destructive.py" '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}' 0 "\"deny\""
check "H3 safe command" "block_destructive.py" '{"tool_name":"Bash","tool_input":{"command":"ls -la"}}' 0 ""

echo "== H4 git_policy =="
check "H4 commit on master" "git_policy.py" '{"tool_name":"Bash","tool_input":{"command":"git commit -m \"feat: x\""}}' 0 "\"deny\""
check "H4 bad branch name" "git_policy.py" '{"tool_name":"Bash","tool_input":{"command":"git checkout -b my-branch"}}' 0 "\"deny\""

echo "== H5 mcp_guard =="
check "H5 merge blocked" "mcp_guard.py" '{"tool_name":"mcp__github__merge_pull_request","tool_input":{}}' 0 "\"deny\""
check "H5 read allowed" "mcp_guard.py" '{"tool_name":"mcp__github__get_issue","tool_input":{}}' 0 "\"allow\""
check "H5 non-mcp passthrough" "mcp_guard.py" '{"tool_name":"Bash","tool_input":{}}' 0 ""

echo "== H6 protect_paths =="
check "H6 protected .env" "protect_paths.py" '{"tool_input":{"file_path":".env"}}' 0 "\"deny\""
check "H6 normal file" "protect_paths.py" '{"tool_input":{"file_path":"src/TaskApi/Program.cs"}}' 0 ""

echo "== H7 git_compress (intercept) =="
# H7's --intercept mode is tested separately below since `check` doesn't pass extra argv.

echo "== H8 auto_format =="
check "H8 non-.cs file is a no-op" "auto_format.py" '{"tool_input":{"file_path":"README.md"}}' 0 ""

echo "== H9 secret_scan =="
check "H9 clean file is a no-op" "secret_scan.py" '{"tool_input":{"file_path":"README.md"}}' 0 ""

echo "== H10 tool_log =="
check "H10 always exits 0" "tool_log.py" '{"session_id":"test","tool_name":"Bash"}' 0 ""

echo "== H11 definition_of_done =="
check "H11 clean tree is a no-op" "definition_of_done.py" '{}' 0 ""

echo "== H12 subagent_gate =="
check "H12 unknown agent is a no-op" "subagent_gate.py" '{"agent_type":"unknown"}' 0 ""
check "H12 planner with no plan file blocks" "subagent_gate.py" '{"agent_type":"story-planner"}' 2 "SubagentStop gate"

echo "== H13 notify =="
check "H13 always exits 0" "notify.py" '{"notification_type":"agent_completed"}' 0 ""

echo "== H14 session_end =="
check "H14 writes a report" "session_end.py" '{"session_id":"test-report","reason":"clear"}' 0 ""

# H7 needs --intercept explicitly since our harness doesn't pass argv through `check`.
out="$(printf '%s' '{"tool_name":"Bash","tool_input":{"command":"git diff"}}' | py "$HOOKS/git_compress.py" --intercept)"
if [[ "$out" == *"\"deny\""* ]]; then
  echo "PASS [H7 intercepts raw git diff]"
  pass=$((pass+1))
else
  echo "FAIL [H7 intercepts raw git diff]: $out"
  fail=$((fail+1))
fi

out="$(printf '%s' '{"tool_name":"Bash","tool_input":{"command":"py .claude/hooks/git_compress.py"}}' | py "$HOOKS/git_compress.py" --intercept)"
if [ -z "$out" ]; then
  echo "PASS [H7 lets its own wrapper through]"
  pass=$((pass+1))
else
  echo "FAIL [H7 lets its own wrapper through]: $out"
  fail=$((fail+1))
fi

rm -rf "$ROOT/.claude/logs" "$ROOT/.claude/work" "$ROOT/.claude/hooks/__pycache__" "$ROOT/.claude/.dod-attempts" "$ROOT/.claude/.format-markers"

echo
echo "== Results: $pass passed, $fail failed =="
[ "$fail" -eq 0 ]
