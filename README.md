# ABC Vim

My personal Vim setup for Linux, macOS, and Windows. Inspired by
[irrigger/ir-vim](https://github.com/irrigger/ir-vim).

## What you get

- The [hybrid](https://github.com/w0ng/vim-hybrid) colour scheme, line numbers,
  mouse support, the system clipboard and persistent undo.
- Seven plugins, managed by Vundle: see [Plugins](#plugins).
- Files changed outside Vim reload when Vim regains focus or you enter the
  buffer, and trailing whitespace is stripped on save.
- 4-space tabs by default, spaces for Python, Vim and YAML. A repo's
  `.editorconfig` overrides that (Vim 9.1 or later, which ships the package).
- ALE lints Python with ruff and C++ with clangd: the installers offer to
  install them, see [ruff and clangd](#ruff-and-clangd).
- [IdeaVim](https://github.com/JetBrains/ideavim) support: `.ideavimrc` loads the
  same `.vimrc`, which skips the parts IdeaVim can't run.

The leader key is `,`. The main mappings:

| Keys                   | Action                                             |
| ---------------------- | -------------------------------------------------- |
| `,w` `,q` `,bd`        | Write, quit, delete the buffer                     |
| `,v` `,h`              | Split vertically, horizontally                     |
| `Ctrl-H/J/K/L`         | Move between splits                                |
| `,bb`                  | Toggle the buffer explorer                         |
| `,e`                   | Run the current file with Python                   |
| `,f`                   | Show the file's full path and copy it              |
| `,x`                   | Edit `~/.vimrc` (it reloads on save)               |
| `,p`                   | Install new plugins (`:PluginInstall`)             |
| `,rn` `,sy`            | Toggle relative line numbers, syntax highlighting  |
| `Space`                | Clear the search highlight                         |

## Plugins

[Vundle](https://github.com/VundleVim/Vundle.vim) manages the plugins. The
installers set it up and install them all. After adding a `Plugin` line to the
`.vimrc`, press `,p` (`:PluginInstall`). `:PluginUpdate` updates them.

| Plugin | What it does | How it's set up here |
| ------ | ------------ | -------------------- |
| [bufexplorer](https://github.com/jlanzarotta/bufexplorer) | Lists the open buffers, to switch between them or close them | `,bb` toggles it. Its own `,bs` and `,bv` open it in a horizontal or a vertical split |
| [auto-pairs](https://github.com/jiangmiao/auto-pairs) | Types the closing bracket, paren or quote for you, and deletes the pair together | Defaults |
| [ALE](https://github.com/dense-analysis/ale) | Lints as you edit and marks the problems in the sign column | Runs only ruff for Python and clangd for C++ (see [ruff and clangd](#ruff-and-clangd)). `:ALENext` and `:ALEPrevious` jump between problems; `:ALEDetail` shows the full message |
| [vim-cpp-enhanced-highlight](https://github.com/octol/vim-cpp-enhanced-highlight) | Extra C++ highlighting for standard library names, class scopes and templates | Class-scope and template highlighting are on |
| [nerdcommenter](https://github.com/preservim/nerdcommenter) | Comments and uncomments code in any language | Defaults: `,cc` comments, `,cu` uncomments and `,c<Space>` toggles the line or the selection |
| [vim-fugitive](https://github.com/tpope/vim-fugitive) | Git inside Vim | Defaults: `:Git` opens the status window, `:Git blame` and `:Gdiffsplit` work on the current file, and `:Git <command>` runs anything else |
| [python-syntax-enhanced](https://github.com/aaronbcarlisle/python-syntax-enhanced) | Python highlighting that understands type annotations | All of its highlighting is on (`python_highlight_all`) |

Two things here aren't Vundle plugins. The hybrid colour scheme is a file in
this repo (`colors/hybrid.vim`), and `.editorconfig` support is a package that
ships with Vim.

## Install

Needs Vim 8.2 or later, which ALE requires. The installers install git and Vim
when they're missing, but don't upgrade an older Vim.

The installers are idempotent, so you can run them multiple times to update. Each installer will:
- Install any missing dependencies (git and vim)
- Set up your vim files in the appropriate location
- Configure ~/.vimrc and ~/.ideavimrc to point to the setup
- Install Vundle and all plugins listed in your .vimrc
- Offer to install ruff and clangd, which ALE uses: see [ruff and clangd](#ruff-and-clangd)

|              | Unix          | Windows (PowerShell)        |
| ------------ | ------------- | --------------------------- |
| Vim files go | `~/.vim`      | `%USERPROFILE%\vimfiles`    |
| Installer    | `install.sh`  | `install.ps1`               |

On Windows, use either set of commands: the Unix ones in Git Bash, including
Git Bash inside WezTerm, or the PowerShell ones. gvim and Git Bash's vim share
one setup: the `.vimrc` finds the abc-vim files in either `~/.vim` or
`%USERPROFILE%\vimfiles`, so it doesn't matter which installer you used.

### Unix

For Linux, macOS, and Git Bash on Windows, including Git Bash inside WezTerm.
Git for Windows already brings git and vim.

On a new Linux machine, install git and curl first, since the commands below
need them. On Ubuntu:

```sh
sudo apt update && sudo apt install -y git curl
```

On Fedora (curl is already there):

```sh
sudo dnf install -y git
```

**Option 1: Download and run the installer**

```sh
curl -fsSL https://raw.githubusercontent.com/aaronbcarlisle/abc-vim/master/install.sh -o abc-vim-install.sh
less abc-vim-install.sh   # review before running -- it installs packages and moves files in $HOME
sh abc-vim-install.sh
```

**Option 2: Clone first, then install from your local copy**

```sh
git clone https://github.com/aaronbcarlisle/abc-vim.git ~/.vim
sh ~/.vim/install.sh
```

### Windows (PowerShell)

**Option 1: Download and run the installer**

```powershell
iwr -useb https://raw.githubusercontent.com/aaronbcarlisle/abc-vim/master/install.ps1 -OutFile abc-vim-install.ps1
notepad abc-vim-install.ps1   # review before running -- it installs packages and moves files in $HOME
powershell -ExecutionPolicy Bypass -File abc-vim-install.ps1
```

**Option 2: Clone first, then install from your local copy**

```powershell
git clone https://github.com/aaronbcarlisle/abc-vim.git $env:USERPROFILE\vimfiles
powershell -ExecutionPolicy Bypass -File $env:USERPROFILE\vimfiles\install.ps1
```

### ruff and clangd

ALE lints Python with ruff and C++ with clangd. At the end, each installer asks
about each one that isn't on your `PATH` yet:

```
Install ruff? (y/n) [y]
```

Enter, or no input at all, means yes. A program that is already installed isn't
asked about, so a second run, from a new terminal, asks nothing. If an install fails, the installer
warns and carries on; ALE stays quiet without the linters and the rest works.

| Where             | ruff                                                      | clangd                                                                         |
| ----------------- | --------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Windows, Git Bash | winget `astral-sh.ruff`                                   | winget `LLVM.clangd`                                                           |
| Ubuntu            | `pipx install ruff`, after installing pipx with apt if needed | apt `clangd`                                                               |
| Fedora            | dnf `ruff`                                                | dnf `clang-tools-extra`                                                        |
| macOS             | `brew install ruff`                                       | `brew install llvm`, which the installer only prints: add its `bin` to `PATH`  |

On Windows, PowerShell falls back to choco or scoop when there is no winget.
When the installer can't run the install itself (no package for your distro, no
known package manager, or you aren't root and have no `sudo`), it prints the
command instead. Open a new terminal afterwards. In Vim, `:ALEInfo` shows which
linters it found.

pipx puts ruff in `~/.local/bin`. On Ubuntu that directory joins `PATH` only at
login, and only if it exists, so log out and in again (or run `pipx ensurepath`
and open a new terminal) before Vim can find ruff.

### Replacing a modified install (`--force` / `-Force`)

By default the installers update an existing abc-vim (or Vundle) checkout with
`git pull --ff-only`, keeping any local commits or edits, and leave it alone
(with a warning) if it can't fast-forward. To replace a checkout that has
local changes or can't fast-forward with a fresh copy instead, add `--force`
(Unix) or `-Force` (PowerShell) to the install command. The old checkout
is backed up to `<dir>.bak.<timestamp>` first, so nothing is lost:

```sh
sh abc-vim-install.sh --force        # Option 1 (downloaded installer)
sh ~/.vim/install.sh --force         # Option 2 (from your clone)
```

```powershell
powershell -ExecutionPolicy Bypass -File abc-vim-install.ps1 -Force                         # Option 1
powershell -ExecutionPolicy Bypass -File $env:USERPROFILE\vimfiles\install.ps1 -Force       # Option 2
```

When run from the installed checkout itself (Option 2), the installer can't
move the directory it is running from, so it copies it to the backup and then
resets it to its upstream branch with `git fetch` and `git reset --hard`. If
the branch has no upstream, it leaves the checkout as-is. Untracked files
don't count as local changes. Use `-h` / `--help` (`-Help` on Windows) to see
the options.

### How the installer works

- **Installing from a local checkout**: If you run the installer from a cloned repository, it installs from that local copy (including any uncommitted changes). If you download the installer standalone, it clones the remote repository instead.
- **Safe file handling**: Nothing is deleted. If abc-vim is already installed, it updates with `git pull --ff-only`, and a checkout that can't fast-forward is left as-is unless you pass `--force` / `-Force` (which also replaces a checkout with local edits or commits). Anything the installer replaces, including ~/.vimrc, ~/.ideavimrc, a ~/.vim that isn't an abc-vim checkout, or (with `--force`) a modified checkout, is moved or copied to a timestamped `.bak.<timestamp>` backup first.
- **Package manager detection**: Dependencies are installed using whatever package manager is available on your system (apt, dnf, yum, pacman, zypper, apk, brew, or port on Unix; winget, choco, or scoop on Windows). If no package manager is found, the installer will stop and let you know what's missing.
- **Windows symlinks**: Creating symlinks on Windows requires Developer Mode or an admin shell. This applies to `install.sh` under Git Bash too, which asks for native symlinks. If these aren't available, the installer copies the config files instead and says so. Note that edits to copied files won't sync with the repository.
- **Custom fork installation**: Set the `ABC_VIM_REPO` environment variable to install from your own fork.

## Credits

Plugins, managed by [Vundle](https://github.com/VundleVim/Vundle.vim):

- [jlanzarotta/bufexplorer](https://github.com/jlanzarotta/bufexplorer)
- [jiangmiao/auto-pairs](https://github.com/jiangmiao/auto-pairs)
- [dense-analysis/ale](https://github.com/dense-analysis/ale)
- [octol/vim-cpp-enhanced-highlight](https://github.com/octol/vim-cpp-enhanced-highlight)
- [preservim/nerdcommenter](https://github.com/preservim/nerdcommenter)
- [tpope/vim-fugitive](https://github.com/tpope/vim-fugitive)
- [aaronbcarlisle/python-syntax-enhanced](https://github.com/aaronbcarlisle/python-syntax-enhanced)

Vendored, not installed by Vundle:

- [w0ng/vim-hybrid](https://github.com/w0ng/vim-hybrid) — shipped directly as `colors/hybrid.vim`, so `:PluginInstall` will not fetch it
