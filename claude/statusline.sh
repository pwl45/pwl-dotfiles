#!/usr/bin/env bash
# Claude Code status line: cwd | context used/total | session cost.
input=$(cat)
IFS=$'\t' read -r dir used size cost < <(jq -r '
  (.context_window.current_usage // {}) as $u
  | [ .workspace.current_dir,
      ($u.input_tokens // 0) + ($u.cache_creation_input_tokens // 0) + ($u.cache_read_input_tokens // 0),
      .context_window.context_window_size // 0,
      .cost.total_cost_usd // 0 ] | @tsv' <<<"$input")
printf '%s | ctx %dk/%dk | $%.2f' "${dir/#$HOME/\~}" $((used / 1000)) $((size / 1000)) "$cost"
