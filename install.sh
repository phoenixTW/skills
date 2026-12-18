#!/usr/bin/env bash
set -euo pipefail

# PhoenixTW Skills Installer
# A flexible installer for AI coding agent skills

VERSION="1.0.0"
REPO="${REPO:-https://github.com/phoenixTW/skills}"
REPO_DIR="${REPO_DIR:-$HOME/.phoenixtw-skills}"
SKILLS_DIR="${SKILLS_DIR:-$REPO_DIR/skills}"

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

# Check if running in the repo
check_in_repo() {
  if [[ -d "skills" && -f "README.md" ]]; then
    return 0
  fi
  return 1
}

# Discover available skills (skips deprecated/ and misc/; same policy as scripts/link-skills.sh)
discover_skills() {
  local skills=()
  local root=""

  if check_in_repo; then
    root="skills"
  elif [[ -d "$SKILLS_DIR" ]]; then
    root="$SKILLS_DIR"
  else
    return 0
  fi

  while IFS= read -r -d '' skill_path; do
    if [[ -f "$skill_path/SKILL.md" ]]; then
      local skill_name
      local category
      skill_name=$(basename "$skill_path")
      category=$(basename "$(dirname "$skill_path")")
      case "$category" in
        deprecated|misc) continue ;;
      esac
      skills+=("$category:$skill_name:$skill_path")
    fi
  done < <(find "$root" -mindepth 2 -maxdepth 2 -type d -print0)

  # Sort skills
  IFS=$'\n' sorted=($(sort <<<"${skills[*]}"))
  unset IFS
  printf '%s\n' "${sorted[@]}"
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
    dirs+=("$HOME/.pi")
  fi
  if [[ -d "$HOME/.cursor" ]]; then
    dirs+=("$HOME/.cursor")
  fi
  if [[ -d "$HOME/.codex" || -d "$HOME/.agents" ]]; then
    dirs+=("$HOME/.agents")
  fi

  printf '%s\n' "${dirs[@]}"
}

# Copy skill to destination
copy_skill() {
  local skill_path="$1"
  local dest_dir="$2"

  local skill_name=$(basename "$skill_path")

  # Create destination directory
  local dest_skill_dir="$dest_dir/skills/$skill_name"
  case "$skill_name" in
    ship|a11y|webperf)
      if [[ "$dest_skill_dir" -ef "$skill_path" ]]; then
        log_success "Already installed: $skill_name"
        return 0
      fi
      if [[ -L "$dest_skill_dir" ]] || { [[ -e "$dest_skill_dir" ]] && ! grep -Fq '<!-- PhoenixTW managed command -->' "$dest_skill_dir/SKILL.md"; }; then
        log_warn "Preserved existing command: $dest_skill_dir"
        return 1
      fi
      ;;
  esac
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

  local agent_dirs=($(get_agent_dirs))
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
    dest_dir=$(eval echo "$dest_dir") # Expand ~ and env vars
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

  # Include the workflow behind each selected audit command.
  local dependencies=()
  local dependency
  for skill in "${skills_to_install[@]}"; do
    IFS=':' read -r category skill_name skill_path <<< "$skill"
    case "$skill_name" in
      ship) dependency=shipping-and-launch ;;
      a11y) dependency=accessibility-engineering ;;
      webperf) dependency=performance-optimization ;;
      *) continue ;;
    esac
    for candidate in "${skills[@]}"; do
      [[ "$candidate" == *":$dependency:"* ]] || continue
      if [[ " ${skills_to_install[*]} ${dependencies[*]:-} " != *" $candidate "* ]]; then
        if [[ -f "$dest_dir/skills/$dependency/SKILL.md" ]]; then
          log_info "Using installed dependency: $dependency"
        else
          dependencies+=("$candidate")
        fi
      fi
      break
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
      esac
    else
      ((failed+=1))
    fi
  done

  if [[ -n "${role_names[*]:-}" ]]; then
    local source_root="${SKILLS_DIR%/}/.."
    if check_in_repo; then source_root="."; fi
    local provider="" agent_dir=""
    case "$(basename "$dest_dir")" in
      .claude) provider=claude; agent_dir="$dest_dir/agents" ;;
      .agents) provider=codex; agent_dir="$(dirname "$dest_dir")/.codex/agents" ;;
      .codex) provider=codex; agent_dir="$dest_dir/agents" ;;
    esac
    if [[ -n "$provider" ]]; then
      if ! bash "$source_root/scripts/install-agents.sh" "$provider" "$agent_dir" copy "${role_names[@]}"; then
        log_warn "Some specialist agents could not be installed. The commands can run inline."
      fi
    else
      log_info "This destination uses the inline audit workflows."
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
  log_info "Run /setup-phoenixtw-skills in your agent to configure the skills."
}

# Run main
main "$@"
