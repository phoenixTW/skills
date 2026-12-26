#!/usr/bin/env bash
set -euo pipefail

# PhoenixTW Skills Installer
# A flexible installer for AI coding agent skills

VERSION="1.1.3"
# Resolve npm's bin symlink and locate the bundled catalog independently of cwd.
script_path="${BASH_SOURCE[0]}"
while [[ -L "$script_path" ]]; do
  script_dir="$(cd "$(dirname "$script_path")" && pwd)"
  script_path="$(readlink "$script_path")"
  [[ "$script_path" = /* ]] || script_path="$script_dir/$script_path"
done
SOURCE_ROOT="$(cd "$(dirname "$script_path")" && pwd)"
SKILLS_DIR="${SKILLS_DIR:-$SOURCE_ROOT/skills}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log_info() {
  echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
  echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warn() {
  echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
  echo -e "${RED}[ERROR]${NC} $1"
}

# Print header
print_header() {
  cat <<'EOF'
  ___  _       _   _      _
 |   \| |_ ___| |_| |_ __| |___
 | |) | '_/ _ \  _|  _/ _` / -_)
 |___/|_| \___/\__|\__\__,_\___|

EOF
}

# Discover promoted and beta skills only.
discover_skills() {
  local skill_path category skill_name
  for category in engineering productivity in-progress; do
    for skill_path in "$SKILLS_DIR/$category"/*; do
      [[ -f "$skill_path/SKILL.md" ]] || continue
      skill_name="$(basename "$skill_path")"
      printf '%s:%s:%s\n' "$category" "$skill_name" "$skill_path"
    done
  done
}

# Extract skill name from SKILL.md
extract_skill_name() {
  local skill_file="$1"
  grep -E '^name:' "$skill_file" | sed 's/name: //' | sed 's/"//g' | xargs
}

# Extract skill description from SKILL.md
extract_skill_description() {
  local skill_file="$1"
  local description
  description=$(sed -n 's/^description:[[:space:]]*//p' "$skill_file")
  case "$description" in
    \"*\") description=${description#\"}; description=${description%\"} ;;
    \'*\') description=${description#\'}; description=${description%\'} ;;
  esac
  printf '%s\n' "$description"
}

# Display available skills
display_skills() {
  local skills=("$@")

  if [[ ${#skills[@]} -eq 0 ]]; then
    log_error "No skills found to install."
    log_info "Make sure you're running this script from the PhoenixTW skills repository root."
    exit 1
  fi

  echo ""
  echo "Available skills:"
  echo ""

  local current_category=""
  for skill in "${skills[@]}"; do
    IFS=':' read -r category skill_name skill_path <<< "$skill"

    if [[ "$category" != "$current_category" ]]; then
      echo -e "${BLUE}## ${category}${NC}"
      current_category="$category"
    fi

    local skill_file="$skill_path/SKILL.md"
    local name=$(extract_skill_name "$skill_file")
    local description=$(extract_skill_description "$skill_file")

    printf "  - %-30s %s\n" "$name" "$description"
  done
  echo ""
}

# Get common agent directories
get_agent_dirs() {
  local dirs=()

  # Check for common agent directories
  if [[ -d "$HOME/.claude" ]]; then
    dirs+=("$HOME/.claude")
  fi
  if [[ -d "$HOME/.pi" ]]; then
    dirs+=("${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}")
  fi
  if [[ -d "$HOME/.cursor" ]]; then
    dirs+=("$HOME/.cursor")
  fi
  if [[ -d "$HOME/.codex" || -d "$HOME/.agents" ]]; then
    dirs+=("$HOME/.agents")
  fi

  [[ ! -d "$HOME/.grok" ]] || dirs+=("$HOME/.grok")
  [[ ! -d "$HOME/.qwen" ]] || dirs+=("$HOME/.qwen")

  if [[ -n "${dirs[*]:-}" ]]; then printf '%s\n' "${dirs[@]}"; fi
}

# Copy skill to destination
copy_skill() {
  local skill_path="$1"
  local dest_dir="$2"

  local skill_name
  skill_name="$(basename "$skill_path")"

  # Create destination directory
  local dest_skill_dir="$dest_dir/skills/$skill_name"
  if [[ "$dest_skill_dir" -ef "$skill_path" ]]; then
    log_success "Already installed: $skill_name"
    return 0
  fi
  case "$skill_name" in
    qa)
      if [[ -e "$dest_skill_dir" || -L "$dest_skill_dir" ]]; then
        if ! grep -Fq '<!-- PhoenixTW managed QA skill -->' "$dest_skill_dir/SKILL.md" &&
           ! { grep -Fq '# QA from a blueprint' "$dest_skill_dir/SKILL.md" && [[ -f "$dest_skill_dir/assets/qa-report.schema.json" ]]; }; then
          log_warn "Preserved another QA skill: $dest_skill_dir. Install the namespaced Phoenix plugin or choose a destination for Kiwi."
          return 1
        fi
      fi
      ;;
    ship|a11y|webperf)
      if [[ -e "$dest_skill_dir" || -L "$dest_skill_dir" ]] && ! grep -Fq '<!-- PhoenixTW managed command -->' "$dest_skill_dir/SKILL.md"; then
        log_warn "Preserved existing command: $dest_skill_dir"
        return 1
      fi
      ;;
  esac
  if [[ -L "$dest_skill_dir" ]]; then
    if diff -qr "$skill_path" "$dest_skill_dir" >/dev/null 2>&1; then
      log_success "Already installed: $skill_name"
      return 0
    fi
    # The skills CLI creates per-harness links to a shared installed copy.
    local shared="$HOME/.agents/skills/$skill_name"
    if [[ "$dest_skill_dir" == "$shared" || -L "$shared" || ! "$dest_skill_dir" -ef "$shared" ]]; then
      log_warn "Preserved existing linked skill: $dest_skill_dir"
      return 1
    fi
  fi
  mkdir -p "$dest_skill_dir" || return 1
  cp -R "$skill_path/." "$dest_skill_dir/" || return 1
  log_success "Installed: $skill_name"
}

# Interactive selection using fzf if available, otherwise numbered menu
select_skills_interactive() {
  local skills=("$@")

  if command -v fzf &> /dev/null; then
    log_info "Use Tab to select a skill and Enter to confirm." >&2

    local selected=()
    while IFS= read -r skill; do
      selected+=("$skill")
    done < <(printf '%s\n' "${skills[@]}" | \
      while IFS=':' read -r category skill_name skill_path; do
        local skill_file="$skill_path/SKILL.md"
        local name=$(extract_skill_name "$skill_file")
        local description=$(extract_skill_description "$skill_file")
        printf '%s:%s:%s\t%-30s %s\n' "$category" "$skill_name" "$skill_path" "$name" "$description"
      done | \
      fzf --multi --height 50% --border --prompt "Select skills to install > " --preview-window hidden \
        --delimiter $'\t' --with-nth 2.. | cut -f1)

    if [[ ${#selected[@]} -eq 0 ]]; then
      log_warn "No skills selected." >&2
      exit 0
    fi

    printf '%s\n' "${selected[@]}"
  else
    echo "" >&2
    log_info "Using numbered menu (fzf not found - install for better UX)" >&2
    echo "" >&2

    for i in "${!skills[@]}"; do
      IFS=':' read -r category skill_name skill_path <<< "${skills[$i]}"
      local skill_file="$skill_path/SKILL.md"
      local name=$(extract_skill_name "$skill_file")
      printf "%3d) %s\n" "$((i+1))" "$name" >&2
    done

    echo "" >&2
    echo "Enter skill numbers (comma-separated, e.g., 1,3,5 or 1-5):" >&2
    read -r input

    local selected=()
    IFS=',' read -ra choices <<< "$input"

    for choice in "${choices[@]}"; do
      # Handle ranges (e.g., 1-5)
      if [[ "$choice" =~ ^[0-9]+-[0-9]+$ ]]; then
        local start=$(echo "$choice" | cut -d'-' -f1)
        local end=$(echo "$choice" | cut -d'-' -f2)
        for ((i=start-1; i<end; i++)); do
          if [[ $i -ge 0 && $i -lt ${#skills[@]} ]]; then
            selected+=("${skills[$i]}")
          fi
        done
      else
        # Single number
        local idx=$((choice-1))
        if [[ $idx -ge 0 && $idx -lt ${#skills[@]} ]]; then
          selected+=("${skills[$idx]}")
        fi
      fi
    done

    if [[ ${#selected[@]} -eq 0 ]]; then
      log_warn "No valid selections." >&2
      exit 0
    fi

    printf '%s\n' "${selected[@]}"
  fi
}

# Main installation function
main() {
  print_header
  echo "PhoenixTW Skills Installer v$VERSION"
  echo ""

  # Discover skills
  local skills=()
  while IFS= read -r skill; do
    skills+=("$skill")
  done < <(discover_skills)

  # Display skills
  display_skills "${skills[@]}"

  # Select destination
  echo "Select destination directory:"
  echo ""

  local agent_dirs=()
  while IFS= read -r dir; do agent_dirs+=("$dir"); done < <(get_agent_dirs)
  local i=1
  for dir in ${agent_dirs[@]+"${agent_dirs[@]}"}; do
    echo "  $i) $dir"
    ((i++))
  done
  echo "  $i) Custom path"
  echo ""

  read -p "Enter option [1-$i]: " dest_choice

  local dest_dir=""

  if [[ "$dest_choice" =~ ^[0-9]+$ ]] && [[ $dest_choice -ge 1 ]] && [[ $dest_choice -le ${#agent_dirs[@]} ]]; then
    dest_dir="${agent_dirs[$((dest_choice-1))]}"
  elif [[ "$dest_choice" == "$i" ]]; then
    read -p "Enter custom path: " dest_dir
    case "$dest_dir" in "~") dest_dir="$HOME" ;; "~/"*) dest_dir="$HOME/${dest_dir#\~/}" ;; esac
  else
    log_error "Invalid selection."
    exit 1
  fi

  if [[ -z "$dest_dir" ]]; then
    log_error "No destination specified."
    exit 1
  fi

  log_info "Installing to: $dest_dir"
  echo ""

  # Select skills
  echo "How would you like to select skills?"
  echo "  1) Select individual skills"
  echo "  2) Install all skills"
  echo "  3) Install by category"
  echo ""

  read -p "Enter option [1-3]: " select_option

  local skills_to_install=()

  case $select_option in
    1)
      while IFS= read -r skill; do
        skills_to_install+=("$skill")
      done < <(select_skills_interactive "${skills[@]}")
      ;;
    2)
      skills_to_install=("${skills[@]}")
      ;;
    3)
      echo ""
      echo "Select categories (comma-separated):"
      echo "  1) engineering"
      echo "  2) productivity"
      echo ""
      read -p "Enter option [1, 2, or 1,2]: " category_choice

      local categories=()
      case $category_choice in
        1)
          categories=("engineering")
          ;;
        2)
          categories=("productivity")
          ;;
        1,2|2,1|,)
          categories=("engineering" "productivity")
          ;;
        *)
          log_error "Invalid selection."
          exit 1
          ;;
      esac

      for category in "${categories[@]}"; do
        for skill in "${skills[@]}"; do
          if [[ "$skill" == "$category:"* ]]; then
            skills_to_install+=("$skill")
          fi
        done
      done
      ;;
    *)
      log_error "Invalid selection."
      exit 1
      ;;
  esac

  if [[ ${#skills_to_install[@]} -eq 0 ]]; then
    log_warn "No skills selected for installation."
    exit 0
  fi

  install_selection "$dest_dir" "" "${skills_to_install[@]}"
}

# Reuse the same selection, dependency and copy logic for CLI and menu installs.
install_selection() {
  local dest_dir="$1" provider="$2"
  shift 2
  local skills_to_install=("$@")
  # Include the workflows behind selected composed commands.
  local dependencies=() required_dependencies=()
  local dependency skill category skill_name skill_path candidate
  for skill in "${skills_to_install[@]}"; do
    IFS=':' read -r category skill_name skill_path <<< "$skill"
    case "$skill_name" in
      ship) required_dependencies=(shipping-and-launch) ;;
      a11y) required_dependencies=(accessibility-engineering) ;;
      webperf) required_dependencies=(performance-optimization) ;;
      phoenixtw-task-to-pr) required_dependencies=(create-worktree blueprint context-engineering coding-standards refactoring tdd codebase-design code-simplification code-review critique github-review qa pr accessibility-engineering performance-optimization) ;;
      qa) required_dependencies=(accessibility-engineering performance-optimization) ;;
      incident-response) required_dependencies=(triage diagnosing-bugs tdd codebase-design coding-standards code-review blast-radius correct pr show-me-your-work unslop) ;;
      show-me-your-work) required_dependencies=(unslop) ;;
      no-prose) required_dependencies=(correct) ;;
      *) continue ;;
    esac
    for dependency in "${required_dependencies[@]}"; do
      for candidate in "${skills[@]}"; do
        [[ "$candidate" == *":$dependency:"* ]] || continue
        if [[ " ${skills_to_install[*]} ${dependencies[*]:-} " != *" $candidate "* ]]; then
          if [[ "$dependency" != qa && -f "$dest_dir/skills/$dependency/SKILL.md" ]]; then
            log_info "Using installed dependency: $dependency"
          else
            dependencies+=("$candidate")
          fi
        fi
        break
      done
    done
  done
  skills_to_install=( ${dependencies[@]+"${dependencies[@]}"} "${skills_to_install[@]}" )

  echo ""
  log_info "Installing ${#skills_to_install[@]} skill(s)..."
  echo ""

  # Install each skill
  local installed=0
  local failed=0
  local role_names=()

  for skill in "${skills_to_install[@]}"; do
    IFS=':' read -r category skill_name skill_path <<< "$skill"

    if copy_skill "$skill_path" "$dest_dir"; then
      ((installed+=1))
      case "$skill_name" in
        ship) role_names+=(phoenix-code-reviewer phoenix-security-auditor phoenix-test-engineer) ;;
        a11y) role_names+=(phoenix-accessibility-auditor) ;;
        webperf) role_names+=(phoenix-web-performance-auditor) ;;
        qa|phoenixtw-task-to-pr) role_names+=(phoenix-qa-general phoenix-qa-automation phoenix-qa-summarizer phoenix-security-auditor phoenix-accessibility-auditor phoenix-web-performance-auditor) ;;
      esac
    else
      ((failed+=1))
    fi
  done

  if [[ -n "${role_names[*]:-}" ]]; then
    local agent_dir=""
    if [[ -z "$provider" ]]; then
      case "$(basename "$dest_dir")" in
        .claude) provider=claude ;;
        .agents|.codex) provider=codex ;;
        .grok) provider=grok ;;
        .qwen) provider=qwen ;;
        agent) [[ "$(basename "$(dirname "$dest_dir")")" != .pi ]] || provider=pi ;;
      esac
    fi
    case "$provider" in
      claude|grok|qwen|pi) agent_dir="$dest_dir/agents" ;;
      codex) agent_dir="$(dirname "$dest_dir")/.codex/agents"
        [[ "$dest_dir" != "$HOME/.agents" ]] || agent_dir="${CODEX_HOME:-$HOME/.codex}/agents" ;;
    esac
    if [[ -n "$provider" ]]; then
      if ! bash "$SOURCE_ROOT/scripts/install-agents.sh" "$provider" "$agent_dir" copy "${role_names[@]}"; then
        log_warn "Some specialist agents could not be installed. Use portable prompts with independent delegation for QA."
        ((failed+=1))
      fi
      if [[ "$provider" == pi ]]; then
        # Pi has no native custom subagents; install its documented extension.
        if ! command -v pi >/dev/null 2>&1; then
          log_warn "Install Pi and rerun to activate specialist agents (pi-subagents)."
          ((failed+=1))
        elif ! pi list | grep -E '^[[:space:]]+npm:pi-subagents(@[^[:space:]]+)?$' >/dev/null; then
          if ! pi install npm:pi-subagents; then
            log_warn "Pi subagent extension installation failed."
            ((failed+=1))
          fi
        fi
      fi
    else
      log_info "This destination uses portable specialist prompts; QA requires independent delegation."
    fi
  fi

  echo ""
  log_success "Installation complete!"
  echo "  Installed: $installed skill(s)"
  if [[ $failed -gt 0 ]]; then
    log_warn "  Failed: $failed skill(s)"
  fi
  echo ""
  log_info "Skills installed to: $dest_dir"
  log_info "Run the setup-phoenixtw-skills skill to configure each project."
  [[ "$failed" -eq 0 || -z "${CLI_MODE:-}" ]]
}

usage() {
  cat <<'EOF'
Usage: phoenixtw-skills [--all | --skill NAME ...] [--agent HOST ...]
Hosts: claude-code, codex, grok-build (grokbuild), qwen-code, pi
Omit --agent to select one or more harnesses interactively.
Defaults to installing all active skills, commands and specialist agents.
Use --interactive for the custom-path and skill selection menu.
EOF
}

select_hosts_interactive() {
  local available=(claude codex grok qwen pi)
  local input choice host invalid
  local choices=()

  echo "Select your agent(s)" >&2
  echo "  1) Claude Code" >&2
  echo "  2) Codex" >&2
  echo "  3) Grok Build" >&2
  echo "  4) Qwen Code" >&2
  echo "  5) Pi" >&2
  echo "  a) All agents" >&2
  echo "  q) Cancel" >&2

  while true; do
    printf '\nEnter one or more choices (e.g. 1,2): ' >&2
    if ! read -r input; then
      log_error "No agent selection received. Pass --agent HOST for unattended installation." >&2
      return 1
    fi
    case "$input" in
      q|Q) return 0 ;;
      a|A) hosts=("${available[@]}"); return 0 ;;
    esac

    hosts=()
    invalid=0
    # Accept either comma-separated or space-separated menu numbers.
    IFS=' ,' read -ra choices <<< "$input"
    for choice in ${choices[@]+"${choices[@]}"}; do
      if [[ ! "$choice" =~ ^[1-5]$ ]]; then
        invalid=1
        break
      fi
      host="${available[$((choice-1))]}"
      if [[ " ${hosts[*]:-} " != *" $host "* ]]; then hosts+=("$host"); fi
    done
    if [[ "$invalid" -eq 0 && -n "${hosts[*]:-}" ]]; then return 0; fi
    hosts=()
    log_warn "Invalid selection. Choose numbers 1-5, a for all, or q to cancel." >&2
  done
}

cli_main() {
  local CLI_MODE=1 all=0
  local hosts=() names=() skills=() selected=()
  local host name skill dest failed=0
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --help|-h) usage; return 0 ;;
      --all) all=1; shift ;;
      --skill|-s|--agent|-a)
        if [[ $# -lt 2 || "$2" == -* ]]; then log_error "Missing value for $1"; return 1; fi
        case "$1" in
          --skill|-s) names+=("$2") ;;
          --agent|-a)
            case "$2" in
              claude-code|claude) host=claude ;;
              codex) host=codex ;;
              grok-build|grokbuild|grok) host=grok ;;
              qwen-code|qwen) host=qwen ;;
              pi) host=pi ;;
              *) log_error "Unsupported harness: $2"; return 1 ;;
            esac
            if [[ " ${hosts[*]:-} " != *" $host "* ]]; then hosts+=("$host"); fi
            ;;
        esac
        shift 2 ;;
      *) log_error "Unknown option: $1"; usage; return 1 ;;
    esac
  done
  if [[ "$all" -eq 1 && -n "${names[*]:-}" ]]; then
    usage; return 1
  fi
  if [[ -z "${names[*]:-}" ]]; then all=1; fi
  while IFS= read -r skill; do skills+=("$skill"); done < <(discover_skills)
  if [[ "$all" -eq 1 ]]; then
    selected=("${skills[@]}")
  else
    for name in "${names[@]}"; do
      local found=0
      for skill in "${skills[@]}"; do
        [[ "$skill" == *":$name:"* ]] || continue
        found=1
        if [[ " ${selected[*]:-} " != *" $skill "* ]]; then selected+=("$skill"); fi
      done
      if [[ "$found" -eq 0 ]]; then log_error "Unknown skill: $name"; return 1; fi
    done
  fi
  if [[ "${#selected[@]}" -eq 0 ]]; then log_error "No skills found in $SKILLS_DIR"; return 1; fi
  if [[ -z "${hosts[*]:-}" ]]; then
    select_hosts_interactive || return 1
    if [[ -z "${hosts[*]:-}" ]]; then return 0; fi
  fi
  for host in "${hosts[@]}"; do
    case "$host" in
      claude) dest="${CLAUDE_CONFIG_DIR:-$HOME/.claude}" ;;
      codex) dest="$HOME/.agents" ;;
      grok) dest="$HOME/.grok" ;;
      qwen) dest="$HOME/.qwen" ;;
      pi) dest="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}" ;;
    esac
    log_info "Installing for $host"
    if ! install_selection "$dest" "$host" "${selected[@]}"; then failed=1; fi
  done
  return "$failed"
}

if [[ $# -eq 1 && "$1" == --interactive ]]; then main; else cli_main "$@"; fi
