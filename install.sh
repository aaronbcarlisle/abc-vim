#!/usr/bin/env sh
# ============================================================================
# ABC Vim - Unix/Linux/macOS installer
#
# Usage (from a clone):  sh install.sh
# Usage (download first, inspect, then run -- preferred over piping to a shell):
#   curl -fsSL https://raw.githubusercontent.com/aaronbcarlisle/abc-vim/master/install.sh -o abc-vim-install.sh
#   less abc-vim-install.sh   # optional: review before running
#   sh abc-vim-install.sh
#
# Options:
#   --force     Replace an existing abc-vim (or Vundle) checkout that has local
#               changes or cannot fast-forward, instead of leaving it as-is.
#               The old checkout is moved (or, when running from it, copied) to
#               a timestamped .bak.<stamp> backup first.
#   -h, --help  Show this help and exit.
#
# This script is idempotent and safe to re-run. It will:
#   1. Install missing dependencies (git, vim) using your package manager.
#   2. Clone (or update) the abc-vim files into ~/.vim (or update an
#      existing checkout in ~/vimfiles).
#   3. Link ~/.vimrc to the tracked config.
#   4. Install (or update) Vundle.
#   5. Install (and update) the plugins listed in the .vimrc.
#   6. Offer to install ruff and clangd, the linters ALE uses (y/n, default y).
# Anything it replaces (~/.vimrc, ~/.ideavimrc, a ~/.vim that is not an abc-vim
# checkout, or with --force a checkout with local changes) is moved to a
# timestamped .bak.<stamp> backup first; nothing is deleted.
# ============================================================================

set -eu

usage() {
    cat <<USAGE
Usage: sh install.sh [--force] [-h|--help]

Install or update ABC Vim in ~/.vim.

  --force     Replace an abc-vim or Vundle checkout that has local changes or
              cannot fast-forward (it is backed up to <dir>.bak.<stamp> first)
              instead of leaving it as-is.
  -h, --help  Show this help and exit.
USAGE
}

FORCE=0
for arg in "$@"; do
    case "$arg" in
        --force)   FORCE=1 ;;
        -h|--help) usage; exit 0 ;;
        *)         printf 'install.sh: unknown option: %s\n\n' "$arg" >&2
                   usage >&2
                   exit 1 ;;
    esac
done

REPO_URL="${ABC_VIM_REPO:-https://github.com/aaronbcarlisle/abc-vim.git}"
VUNDLE_URL="https://github.com/VundleVim/Vundle.vim.git"
VIM_DIR="$HOME/.vim"
VIMRC="$HOME/.vimrc"
IDEAVIMRC="$HOME/.ideavimrc"

# On Windows, install.ps1 installs to ~/vimfiles instead, and the .vimrc finds
# either. If that is where the existing abc-vim checkout lives, update it
# rather than creating a second copy in ~/.vim.
if [ ! -d "$VIM_DIR/.git" ] && [ -d "$HOME/vimfiles/.git" ] && \
   [ -f "$HOME/vimfiles/colors/hybrid.vim" ]; then
    VIM_DIR="$HOME/vimfiles"
fi
VUNDLE_DIR="$VIM_DIR/bundle/Vundle.vim"

# --- pretty logging --------------------------------------------------------
info() { printf '\033[0;32m[abc-vim]\033[0m %s\n' "$1"; }
warn() { printf '\033[0;33m[abc-vim]\033[0m %s\n' "$1" >&2; }
err()  { printf '\033[0;31m[abc-vim]\033[0m %s\n' "$1" >&2; }

stamp() { date +%Y%m%d%H%M%S; }
have()  { command -v "$1" >/dev/null 2>&1; }

# has_upstream DIR - true when the checkout's branch tracks a remote branch.
has_upstream() { git -C "$1" rev-parse --verify -q '@{u}' >/dev/null 2>&1; }

# has_local_changes DIR - true when the checkout has uncommitted changes to
# tracked files, or commits its upstream does not have. Untracked files are
# ignored: vim itself writes some (netrw history, help tags).
has_local_changes() {
    [ -n "$(git -C "$1" status --porcelain --untracked-files=no 2>/dev/null)" ] && return 0
    has_upstream "$1" || return 1
    [ -n "$(git -C "$1" rev-list '@{u}..HEAD' 2>/dev/null)" ]
}

# update_checkout DIR URL NAME - fast-forward the git checkout at DIR. With
# --force, a checkout that has local changes or cannot fast-forward is moved
# to DIR.bak.<stamp> and re-cloned from URL; without it, it is left as-is.
update_checkout() {
    if [ "$FORCE" -eq 1 ] && has_local_changes "$1"; then
        warn "$1 has local changes - replacing it (--force)."
    elif git -C "$1" pull --ff-only; then
        return 0
    elif [ "$FORCE" -eq 0 ]; then
        warn "Could not fast-forward $3; leaving it as-is (re-run with --force to replace it)."
        return 0
    else
        warn "Could not fast-forward $3 - replacing it (--force)."
    fi
    backup="$1.bak.$(stamp)"
    warn "Moving $1 to $backup"
    mv "$1" "$backup"
    git clone "$2" "$1"
}

# reset_in_place DIR - --force for the checkout this script is running from,
# which cannot be moved: copy it to DIR.bak.<stamp>, then hard-reset it to its
# upstream branch.
reset_in_place() {
    if ! has_upstream "$1"; then
        warn "$1 has no upstream branch to reset to; leaving it as-is."
        return 0
    fi
    backup="$1.bak.$(stamp)"
    warn "Copying $1 to $backup, then resetting it to its upstream (--force)."
    # Copy the physical directory: when DIR is a symlink, cp -a would copy just
    # the link, and the reset below would then change the "backup" too.
    cp -a "$(CDPATH='' cd -- "$1" && pwd -P)" "$backup"
    if ! git -C "$1" fetch; then
        warn "git fetch failed in $1; leaving it as-is (backup at $backup)."
        return 0
    fi
    git -C "$1" reset --hard '@{u}'
}

# Git Bash / MSYS2 / Cygwin: a plain `ln -s` silently makes a *copy* there, so
# ~/.vimrc would drift from the repo. Ask for a real Windows symlink (works
# with Developer Mode or an admin shell); nativestrict makes ln fail instead of
# copying, so link_file can say what actually happened.
case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
        export MSYS="${MSYS:+$MSYS }winsymlinks:nativestrict"
        export CYGWIN="${CYGWIN:+$CYGWIN }winsymlinks:nativestrict"
        ;;
esac

# link_file TARGET LINK - symlink LINK to TARGET, or copy when not allowed.
link_file() {
    if ln -s "$1" "$2" 2>/dev/null; then
        info "Linked $2 -> $1"
    else
        cp "$1" "$2"
        warn "Symlinks unavailable - copied $1 to $2 instead (edits in $2 will not track the repo; enable Windows Developer Mode and re-run to link)."
    fi
}

# --- dependency installation -----------------------------------------------
# Uses sudo only when not root. ROOT_OK is 0 when there is no sudo to use.
SUDO=""
ROOT_OK=1
if [ "$(id -u)" -ne 0 ]; then
    if have sudo; then SUDO="sudo "; else ROOT_OK=0; fi
fi

# Picks whatever package manager is available.
install_pkg() {
    pkg="$1"
    if   have apt-get; then $SUDO apt-get update && $SUDO apt-get install -y "$pkg"
    elif have dnf;     then $SUDO dnf install -y "$pkg"
    elif have yum;     then $SUDO yum install -y "$pkg"
    elif have pacman;  then $SUDO pacman -S --noconfirm "$pkg"
    elif have zypper;  then $SUDO zypper install -y "$pkg"
    elif have apk;     then $SUDO apk add "$pkg"
    elif have brew;    then brew install "$pkg"
    elif have port;    then $SUDO port install "$pkg"
    else
        err "No supported package manager found. Please install '$pkg' manually and re-run."
        return 1
    fi
}

ensure_dep() {
    if have "$1"; then
        return 0
    fi
    warn "'$1' is not installed - attempting to install it..."
    # stdin from /dev/null so the installer can't read answers meant for the prompts
    if install_pkg "$1" < /dev/null && have "$1"; then
        info "Installed '$1'."
    else
        err "Could not install '$1'. Aborting."
        exit 1
    fi
}

ensure_dep git
ensure_dep vim

# --- locate a local checkout -----------------------------------------------
# If this script is being run from inside an abc-vim git checkout, install from
# that working tree (picking up local/uncommitted edits) instead of cloning the
# remote. When piped/downloaded standalone, fall back to the remote clone.
SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" 2>/dev/null && pwd -P) || SCRIPT_DIR=""
LOCAL_SRC=""
if [ -n "$SCRIPT_DIR" ]; then
    src_top=$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null) || src_top=""
    # Git for Windows prints C:/Users/..., while $HOME is /c/Users/... under
    # Git Bash: canonicalize so the in-place check below sees the same dir
    # (otherwise it tries to move the checkout it is running from).
    [ -n "$src_top" ] && src_top=$(CDPATH='' cd -- "$src_top" 2>/dev/null && pwd -P) || true
    # Require markers specific to abc-vim, not just any repo with a root .vimrc,
    # so we never recursively copy an unrelated dotfiles/home tree into ~/.vim.
    if [ -n "$src_top" ] && [ -f "$src_top/.vimrc" ] && \
       [ -f "$src_top/colors/hybrid.vim" ] && [ -f "$src_top/install.ps1" ]; then
        LOCAL_SRC="$src_top"
    fi
fi

# --- clone, copy, or update the vim files ----------------------------------
VIM_DIR_REAL=""
[ -d "$VIM_DIR" ] && VIM_DIR_REAL=$(CDPATH='' cd -- "$VIM_DIR" && pwd -P)

if [ -n "$LOCAL_SRC" ] && [ "$LOCAL_SRC" = "$VIM_DIR_REAL" ]; then
    info "Running from the canonical checkout at $VIM_DIR - updating it in place."
    if [ "$FORCE" -eq 1 ] && has_local_changes "$VIM_DIR"; then
        warn "$VIM_DIR has local changes."
        reset_in_place "$VIM_DIR"
    elif git -C "$VIM_DIR" pull --ff-only; then
        :
    elif [ "$FORCE" -eq 1 ]; then
        warn "Could not fast-forward $VIM_DIR."
        reset_in_place "$VIM_DIR"
    else
        warn "Could not fast-forward $VIM_DIR; leaving it as-is (re-run with --force to reset it)."
    fi
elif [ -n "$LOCAL_SRC" ]; then
    info "Installing from local checkout $LOCAL_SRC"
    if [ -e "$VIM_DIR" ]; then
        backup="$VIM_DIR.bak.$(stamp)"
        warn "$VIM_DIR already exists - moving it to $backup"
        mv "$VIM_DIR" "$backup"
    fi
    # copy the working tree verbatim (including .git) so uncommitted edits are
    # preserved and future 'git pull' updates still work.
    cp -a "$LOCAL_SRC" "$VIM_DIR"
elif [ -d "$VIM_DIR/.git" ]; then
    info "$VIM_DIR already exists - updating it instead of re-cloning."
    update_checkout "$VIM_DIR" "$REPO_URL" "$VIM_DIR"
elif [ -e "$VIM_DIR" ]; then
    # Something is already at ~/.vim but it is not an abc-vim checkout.
    backup="$VIM_DIR.bak.$(stamp)"
    warn "$VIM_DIR exists but is not an abc-vim git checkout - moving it to $backup"
    mv "$VIM_DIR" "$backup"
    git clone "$REPO_URL" "$VIM_DIR"
else
    git clone "$REPO_URL" "$VIM_DIR"
fi

# Make sure the runtime scratch directories used by the .vimrc exist.
mkdir -p "$VIM_DIR/swap" "$VIM_DIR/backup" "$VIM_DIR/undo" "$VIM_DIR/bundle"

# --- link ~/.vimrc ---------------------------------------------------------
TARGET_VIMRC="$VIM_DIR/.vimrc"
if [ ! -f "$TARGET_VIMRC" ]; then
    err "Expected $TARGET_VIMRC to exist after clone but it is missing. Aborting."
    exit 1
fi

if [ -L "$VIMRC" ]; then
    # Already a symlink - just repoint it.
    rm -f "$VIMRC"
elif [ -e "$VIMRC" ]; then
    backup="$VIMRC.bak.$(stamp)"
    warn "Existing $VIMRC found - backing it up to $backup"
    mv "$VIMRC" "$backup"
fi
link_file "$TARGET_VIMRC" "$VIMRC"

# --- link ~/.ideavimrc (IdeaVim support) -----------------------------------
TARGET_IDEAVIMRC="$VIM_DIR/.ideavimrc"
if [ -f "$TARGET_IDEAVIMRC" ]; then
    if [ -L "$IDEAVIMRC" ]; then
        rm -f "$IDEAVIMRC"
    elif [ -e "$IDEAVIMRC" ]; then
        backup="$IDEAVIMRC.bak.$(stamp)"
        warn "Existing $IDEAVIMRC found - backing it up to $backup"
        mv "$IDEAVIMRC" "$backup"
    fi
    link_file "$TARGET_IDEAVIMRC" "$IDEAVIMRC"
fi

# --- install or update Vundle ----------------------------------------------
if [ -d "$VUNDLE_DIR/.git" ]; then
    info "Vundle already installed - updating it."
    update_checkout "$VUNDLE_DIR" "$VUNDLE_URL" "Vundle"
elif [ -e "$VUNDLE_DIR" ]; then
    backup="$VUNDLE_DIR.bak.$(stamp)"
    warn "$VUNDLE_DIR exists but is not a git checkout - moving it to $backup"
    mv "$VUNDLE_DIR" "$backup"
    git clone "$VUNDLE_URL" "$VUNDLE_DIR"
else
    git clone "$VUNDLE_URL" "$VUNDLE_DIR"
fi

# --- install the plugins ---------------------------------------------------
info "Installing and updating plugins via Vundle..."
# stdin from /dev/null: vim spins forever on a closed stdin and would eat piped answers.
if ! vim +PluginUpdate +qall > /dev/null 2>&1 < /dev/null; then
    err "Vim exited non-zero during plugin installation. Re-run 'vim +PluginUpdate' to retry."
    exit 1
fi

# --- offer ruff and clangd (the linters ALE uses) ---------------------------
# pipx puts ruff in ~/.local/bin: add it to PATH now, so a ruff from an earlier
# run is found and not offered again.
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) PATH="$PATH:$HOME/.local/bin" ;;
esac

# pkg_cmd PROGRAM - set CMD to the command that installs PROGRAM (empty when
# this system has no package for it), and RUN to 0 when it can't be run from here.
pkg_cmd() {
    CMD=""
    RUN=1
    case "$(uname -s)" in
        MINGW*|MSYS*|CYGWIN*)
            # Git Bash installs Windows programs; its own pacman is not for this.
            have winget || return 0
            [ "$1" = ruff ] && winget_id=astral-sh.ruff || winget_id=LLVM.clangd
            CMD="winget install --id $winget_id -e --source winget --accept-source-agreements --accept-package-agreements"
            return 0 ;;
    esac
    if have apt-get; then
        RUN=$ROOT_OK
        # update first: a new machine's package lists are empty. It runs on its
        # own (;) so an offline update doesn't stop an install from the cache.
        if [ "$1" = clangd ]; then
            CMD="${SUDO}apt-get update; ${SUDO}apt-get install -y clangd"
        elif have pipx; then
            CMD="pipx install ruff"
            RUN=1
        else
            # Ubuntu has no ruff package
            CMD="${SUDO}apt-get update; ${SUDO}apt-get install -y pipx && pipx install ruff"
        fi
    elif have dnf; then
        RUN=$ROOT_OK
        [ "$1" = ruff ] && CMD="${SUDO}dnf install -y ruff" || CMD="${SUDO}dnf install -y clang-tools-extra"
    elif have pacman; then
        RUN=$ROOT_OK
        [ "$1" = ruff ] && CMD="${SUDO}pacman -S --noconfirm ruff" || CMD="${SUDO}pacman -S --noconfirm clang"
    elif have brew; then
        if [ "$1" = ruff ]; then
            CMD="brew install ruff"
        else
            # brew's llvm is keg-only, so clangd isn't on PATH until the user adds it
            CMD="brew install llvm, then add its bin directory to PATH"
            RUN=0
        fi
    fi
}

# offer PROGRAM - unless PROGRAM is on PATH, ask whether to install it; yes is the default.
offer() {
    have "$1" && return 0
    pkg_cmd "$1"
    printf 'Install %s? (y/n) [y] ' "$1"
    reply=''             # bash leaves it unset when stdin is closed, which set -u rejects
    read -r reply || :   # end of input leaves the reply empty, or holding an unterminated line
    cr=$(printf '\r')
    case "$reply" in
        ''|"$cr"|[Yy]*)
            if [ -z "$CMD" ]; then
                warn "No package for $1 here. Install it with your package manager."
            elif [ "$RUN" -eq 0 ]; then
                warn "To install $1 yourself: $CMD"
            else
                # stdin from /dev/null so the installer can't read the next answer
                eval "$CMD" < /dev/null || warn "Installing $1 failed. To install it yourself: $CMD"
            fi ;;
    esac
}

# One group to the end of the file: bash piped a script (curl ... | bash) parses
# all of it before the first read, so the reads can't take the script's own lines.
{
    offer ruff
    offer clangd

    info "All done! Start vim to enjoy your ABC Vim setup."
}
