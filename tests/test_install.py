"""Scenario tests for the ruff and clangd step of install.sh and install.ps1.

Run from the repo root:  python -B -m unittest discover -s tests -v

Every test gets a temp HOME and a bin/ of logging fakes that is first on PATH.
The abc-vim and Vundle remotes are local bare repos, git may only use the file
protocol, and PATH is built so that no real ruff, clangd or package manager is
reachable.

The install.sh tests run under Git Bash's bash on Windows and `sh` elsewhere and
pick the platform with a fake `uname`. The install.ps1 tests run on Windows only,
under each of `powershell` and `pwsh` that is present.

Each question has to reach stdout when stdin is piped. `Read-Host "..."` writes no
prompt then, in either PowerShell.
"""

import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
IS_WINDOWS = os.name == "nt"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
VUNDLE_URL = "https://github.com/VundleVim/Vundle.vim.git"
# Never resolvable from the real machine; present only when a test fakes them.
MANAGED = ("ruff", "clangd", "winget", "choco", "scoop", "pipx", "apt-get", "dnf", "pacman", "brew", "sudo")
PS_SHELLS = [s for s in ("powershell", "pwsh") if shutil.which(s)] if IS_WINDOWS else []
TIMEOUT = 180

# Git Bash's launcher puts /usr/bin (real vim, uname, id) ahead of the inherited
# PATH, and System32 may hold a sudo, so PATH is rebuilt inside the shell.
SH_WRAPPER = r"""
if [ -n "${FAKE_BIN_WINDOWS:-}" ]; then
    fake=$(cygpath -u "$FAKE_BIN_WINDOWS")
    git_dir=$(dirname "$(command -v git)")
    PATH="$fake:/usr/bin:$git_dir"
    export PATH
else
    fake=${PATH%%:*}
fi
for tool in %s; do
    found=$(command -v "$tool" || true)
    case $found in
        ''|"$fake"/*) ;;
        *) echo "test harness: a real $tool is reachable: $found" >&2; exit 97 ;;
    esac
done
[ -n "${CLOSE_STDIN:-}" ] && exec <&-
exec "${BASH:-sh}" "$1"
""" % " ".join(MANAGED)

FIXTURES = None  # temp directory shared by all tests, read-only once built


def git(*args, cwd=None):
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError("git %s failed (%d): %s" % (" ".join(args), proc.returncode, proc.stderr))
    return proc.stdout


def git_root():
    """Git for Windows' install directory, from <root>/mingw64/libexec/git-core."""
    return Path(git("--exec-path").strip()).parents[2]


def make_bare_repo(name, files):
    seed = FIXTURES / (name + "-seed")
    for rel, data in files.items():
        path = seed / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    git("init", "-q", "-b", "master", cwd=seed)
    git("config", "core.autocrlf", "false", cwd=seed)
    git("add", "-A", cwd=seed)
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.com", "commit", "-q", "-m", "fixture", cwd=seed)
    git("clone", "-q", "--bare", str(seed), str(FIXTURES / (name + ".git")))


def remove_tree(path):
    for dirpath, _dirs, files in os.walk(path):
        for name in files:
            full = os.path.join(dirpath, name)
            if not os.path.islink(full):
                os.chmod(full, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
    shutil.rmtree(path)


def setUpModule():
    global FIXTURES
    FIXTURES = Path(os.path.realpath(tempfile.mkdtemp(prefix="abc-vim-fixtures-")))
    tracked = [rel for rel in git("-C", str(REPO_ROOT), "ls-files").splitlines() if (REPO_ROOT / rel).is_file()]
    make_bare_repo("abc-vim", {rel: (REPO_ROOT / rel).read_bytes() for rel in tracked})
    make_bare_repo("vundle", {"autoload/vundle.vim": b'" fixture Vundle\n'})
    if not IS_WINDOWS:
        tools = FIXTURES / "tools"
        tools.mkdir()
        for directory in ("/usr/bin", "/bin", os.path.dirname(shutil.which("git"))):
            for entry in os.listdir(directory):
                if entry not in MANAGED and not os.path.lexists(tools / entry):
                    os.symlink(os.path.join(directory, entry), tools / entry)


def tearDownModule():
    remove_tree(FIXTURES)


def prompt(program):
    return "Install %s? (y/n) [y]" % program


class Result:
    def __init__(self, proc):
        self.returncode = proc.returncode
        raw = proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")
        self.output = ANSI.sub("", raw).replace("\r\n", "\n")

    def beyond_prompts(self):
        """Output with the two questions removed: what the installer says about the programs."""
        return self.output.replace(prompt("ruff"), "").replace(prompt("clangd"), "")


class Sandbox:
    def __init__(self, interp):
        self.interp = interp
        self.root = Path(os.path.realpath(tempfile.mkdtemp(prefix="abc-vim-test-")))
        self.home = self.root / "home"
        self.bin = self.root / "bin"
        self.downloads = self.root / "downloads"  # outside any checkout, so the installer clones
        self.log = self.root / "calls.log"
        self.gitconfig = self.root / "gitconfig"
        for d in (self.home, self.bin, self.downloads, self.root / "appdata", self.root / "localappdata"):
            d.mkdir()
        self.gitconfig.write_text(
            "[user]\n\tname = Test User\n\temail = test@example.com\n"
            '[url "%s"]\n\tinsteadOf = %s\n' % ((FIXTURES / "vundle.git").as_uri(), VUNDLE_URL),
            encoding="utf-8")
        if interp == "sh":
            shutil.copyfile(REPO_ROOT / "install.sh", self.downloads / "install.sh")
            self._script("vim", 'printf \'%s\\n\' "vim $*" >> "$FAKE_LOG"\n')
            self._script(".tool", "exit 0\n")
            self.uname("Linux")
            self.user_id(1000)
        else:
            self._copy_ps1()
            self._cmd("vim", '>>"%FAKE_LOG%" echo vim %*\r\n')
            self._cmd_file(".tool", "")

    def cleanup(self):
        remove_tree(self.root)

    def _copy_ps1(self):
        # The registry PATH would expose the real package managers, so the copy
        # under test reads a stand-in that env() sets to the sandbox PATH.
        source = (REPO_ROOT / "install.ps1").read_bytes()
        lookup = rb"\[(?:System\.)?Environment\]::GetEnvironmentVariable\(\s*['\"]Path['\"]\s*,\s*['\"]%s['\"]\s*\)"
        source = re.sub(lookup % b"Machine", lambda _: b"$env:FAKE_REGISTRY_PATH", source, flags=re.I)
        source = re.sub(lookup % b"User", lambda _: b"''", source, flags=re.I)
        if re.search(rb"GetEnvironmentVariable\(\s*['\"]Path['\"]", source, flags=re.I):
            raise AssertionError("test harness: install.ps1 reads the registry PATH in a form the harness misses")
        (self.downloads / "install.ps1").write_bytes(source)

    # --- fakes ----------------------------------------------------------------
    def _script(self, name, body):
        path = self.bin / name
        path.write_bytes(("#!/bin/sh\n" + body).encode("utf-8"))
        path.chmod(0o755)

    def _cmd_file(self, filename, body):
        (self.bin / filename).write_bytes(("@echo off\r\n" + body + "exit /b 0\r\n").encode("utf-8"))

    def _cmd(self, name, body):
        self._cmd_file(name + ".cmd", body)

    def uname(self, system):
        self._script("uname", "echo %s\n" % system)

    def user_id(self, uid):
        self._script("id", "echo %d\n" % uid)

    def sudo(self):
        self._script("sudo", 'printf \'%s\\n\' "sudo $*" >> "$FAKE_LOG"\nexec "$@"\n')

    def manager(self, *names, fail=False, drain=False):
        """Fake package managers. A successful install puts the fake program in bin/."""
        for name in names:
            if self.interp == "sh":
                self._script(name, self._sh_manager(name, fail, drain))
                if name == "apt-get":
                    self._script(".pipx", self._sh_manager("pipx", fail, drain))
            else:
                self._cmd(name, self._cmd_manager(name, fail))

    @staticmethod
    def _sh_manager(name, fail, drain):
        body = 'printf \'%%s\\n\' "%s $*" >> "$FAKE_LOG"\n' % name
        if drain:
            body += "cat > /dev/null\n"
        if fail:
            return body + "echo 'fake manager: failed' >&2\nexit 1\n"
        return body + (
            "d=${0%/*}\n"
            'for arg in "$@"; do\n'
            "    case $arg in\n"
            '        ruff|astral-sh.ruff) cp "$d/.tool" "$d/ruff" ;;\n'
            '        clangd|LLVM.clangd|clang|clang-tools-extra|llvm) cp "$d/.tool" "$d/clangd" ;;\n'
            '        pipx) cp "$d/.pipx" "$d/pipx" ;;\n'
            "    esac\n"
            "done\n"
            "exit 0\n")

    @staticmethod
    def _cmd_manager(name, fail):
        body = '>>"%%FAKE_LOG%%" echo %s %%*\r\n' % name
        if fail:
            return body + "echo fake manager: failed 1>&2\r\nexit /b 1\r\n"
        body += "for %%a in (%*) do (\r\n"
        for package, program in (("ruff", "ruff"), ("astral-sh.ruff", "ruff"),
                                 ("LLVM.clangd", "clangd"), ("llvm", "clangd")):
            body += 'if /i "%%%%~a"=="%s" copy /y "%%~dp0.tool" "%%~dp0%s.cmd" >nul\r\n' % (package, program)
        return body + ")\r\n"

    def present(self, *programs):
        for program in programs:
            if self.interp == "sh":
                self._script(program, "exit 0\n")
            else:
                self._cmd(program, "")

    # --- running --------------------------------------------------------------
    def env(self):
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith("GIT_") and k.upper() not in ("PATH", "PSMODULEPATH")}
        drive, tail = os.path.splitdrive(str(self.home))
        env.update({
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "HOMEDRIVE": drive,
            "HOMEPATH": tail,
            "APPDATA": str(self.root / "appdata"),
            "LOCALAPPDATA": str(self.root / "localappdata"),
            "ABC_VIM_REPO": str(FIXTURES / "abc-vim.git"),
            "GIT_CONFIG_GLOBAL": str(self.gitconfig),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ALLOW_PROTOCOL": "file",
            "GIT_TERMINAL_PROMPT": "0",
            "FAKE_LOG": str(self.log) if self.interp != "sh" else self.log.as_posix(),
        })
        if self.interp != "sh":
            windows = Path(os.environ["SystemRoot"])
            dirs = [self.bin, git_root() / "cmd", windows / "System32", windows,
                    windows / "System32" / "WindowsPowerShell" / "v1.0"]
            for directory in dirs[1:]:
                for tool in MANAGED:
                    # sudo ships in System32 and install.ps1 has no use for it.
                    if tool != "sudo" and any(os.path.lexists(directory / (tool + ext))
                                              for ext in (".exe", ".cmd", ".bat", ".ps1")):
                        raise AssertionError("test harness: a real %s is in %s" % (tool, directory))
            env["PATH"] = env["FAKE_REGISTRY_PATH"] = os.pathsep.join(str(d) for d in dirs)
        elif IS_WINDOWS:
            env["FAKE_BIN_WINDOWS"] = str(self.bin)
            env["PATH"] = os.pathsep.join([str(git_root() / "cmd"), os.path.join(os.environ["SystemRoot"], "System32")])
        else:
            env["PATH"] = str(self.bin) + os.pathsep + str(FIXTURES / "tools")
        return env

    def run(self, stdin=b"", close_stdin=False, noninteractive=False):
        """Run the installer with exactly `stdin` (bytes, so line endings are the test's choice).

        close_stdin (sh only) closes the installer's stdin outright; noninteractive (PowerShell only) passes -NonInteractive.
        """
        env = self.env()
        if close_stdin:
            env["CLOSE_STDIN"] = "1"
        if self.interp == "sh":
            if IS_WINDOWS:
                bash = str(git_root() / "bin" / "bash.exe")
            else:
                bash = shutil.which("sh")
            argv = [bash, "-c", SH_WRAPPER, "wrapper", (self.downloads / "install.sh").as_posix()]
        else:
            argv = [shutil.which(self.interp), "-NoProfile", "-ExecutionPolicy", "Bypass"]
            if noninteractive:
                argv.append("-NonInteractive")
            argv += ["-File", str(self.downloads / "install.ps1")]
        return Result(subprocess.run(argv, input=stdin, capture_output=True, env=env, cwd=str(self.root),
                                     timeout=TIMEOUT))

    # --- observations -----------------------------------------------------------
    def calls(self):
        if not self.log.is_file():
            return []
        return [line.strip() for line in self.log.read_text(encoding="utf-8", errors="replace").splitlines()]

    def installs(self):
        """Package manager install calls, without sudo's own lines or index refreshes."""
        out = []
        for call in self.calls():
            words = call.split()
            if words[0] not in ("vim", "sudo") and any(w == "install" or w.startswith("-S") for w in words[1:]):
                out.append(call)
        return out

    def home_files(self):
        out = {}
        for dirpath, dirs, files in os.walk(self.home):
            # pwsh writes its own startup cache under %USERPROFILE%\AppData.
            dirs[:] = [d for d in dirs if d not in (".git", "AppData")]
            for name in files:
                full = Path(dirpath) / name
                out[full.relative_to(self.home).as_posix()] = full.read_bytes()
        return out


class InstallerTest(unittest.TestCase):
    def sandbox(self, interp):
        box = Sandbox(interp)
        self.addCleanup(box.cleanup)
        return box

    def assertSucceeded(self, result):
        self.assertEqual(result.returncode, 0, result.output)

    def assertAsked(self, result, *programs):
        for program in ("ruff", "clangd"):
            expected = 1 if program in programs else 0
            self.assertEqual(result.output.count(prompt(program)), expected,
                             "expected %d %r prompt(s) in:\n%s" % (expected, prompt(program), result.output))

    def assertSaysAbout(self, result, *patterns):
        for pattern in patterns:
            self.assertRegex(result.beyond_prompts(), re.compile(pattern, re.I))


class ShInstallerTest(InstallerTest):
    def git_bash_box(self, **manager_options):
        box = self.sandbox("sh")
        box.uname("MINGW64_NT-10.0-26300")
        box.manager("winget", **manager_options)
        return box

    def linux_box(self, manager, sudo=True, **manager_options):
        box = self.sandbox("sh")
        box.manager(manager, **manager_options)
        if sudo:
            box.sudo()
        return box

    def assertWingetCalls(self, calls, *ids):
        self.assertEqual(len(calls), len(ids), calls)
        for call, package in zip(calls, ids):
            self.assertTrue(call.startswith("winget install "), call)
            self.assertIn("--id %s -e" % package, call)
            self.assertIn("--source winget", call)
            self.assertIn("--accept-source-agreements", call)
            self.assertIn("--accept-package-agreements", call)
            self.assertNotIn("--scope", call)

    # --- prompting --------------------------------------------------------------
    def test_eof_means_yes_and_both_are_offered_after_the_plugin_step(self):
        box = self.git_bash_box()
        result = box.run(stdin=b"")
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        out = result.output
        self.assertLess(out.index("Installing and updating plugins"), out.index(prompt("ruff")))
        self.assertLess(out.index(prompt("ruff")), out.index(prompt("clangd")))
        self.assertWingetCalls(box.installs(), "astral-sh.ruff", "LLVM.clangd")
        self.assertEqual(box.calls()[0], "vim +PluginUpdate +qall")

    def test_empty_replies_mean_yes(self):
        box = self.git_bash_box()
        result = box.run(stdin=b"\n\n")
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertWingetCalls(box.installs(), "astral-sh.ruff", "LLVM.clangd")

    def test_replies_starting_with_n_skip(self):
        box = self.git_bash_box()
        result = box.run(stdin=b"n\nNo\n")
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertEqual(box.installs(), [])

    def test_an_unrecognised_reply_skips(self):
        box = self.git_bash_box()
        result = box.run(stdin=b"q\nq\n")
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertEqual(box.installs(), [])

    def test_crlf_replies_are_read_like_lf_replies(self):
        box = self.git_bash_box()
        result = box.run(stdin=b"\r\nn\r\n")
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertWingetCalls(box.installs(), "astral-sh.ruff")

    # --- already installed ------------------------------------------------------
    def test_a_program_on_path_is_not_offered(self):
        for present, missing, package in (("ruff", "clangd", "LLVM.clangd"), ("clangd", "ruff", "astral-sh.ruff")):
            with self.subTest(present=present):
                box = self.git_bash_box()
                box.present(present)
                result = box.run()
                self.assertSucceeded(result)
                self.assertAsked(result, missing)
                self.assertWingetCalls(box.installs(), package)

    def test_second_run_changes_nothing(self):
        box = self.git_bash_box()
        first = box.run()
        self.assertSucceeded(first)
        self.assertAsked(first, "ruff", "clangd")
        calls, files = box.installs(), box.home_files()
        second = box.run()
        self.assertSucceeded(second)
        self.assertAsked(second)
        self.assertEqual(box.installs(), calls)
        self.assertEqual(box.home_files(), files)

    # --- platforms --------------------------------------------------------------
    def test_every_git_bash_uname_uses_winget_even_with_other_managers(self):
        for system in ("MINGW64_NT-10.0", "MSYS_NT-10.0", "CYGWIN_NT-10.0"):
            with self.subTest(uname=system):
                box = self.git_bash_box()
                box.uname(system)
                box.manager("pacman")
                result = box.run()
                self.assertSucceeded(result)
                self.assertWingetCalls(box.installs(), "astral-sh.ruff", "LLVM.clangd")

    def test_apt_bootstraps_pipx_for_ruff_and_uses_sudo(self):
        box = self.linux_box("apt-get")
        result = box.run()
        self.assertSucceeded(result)
        self.assertEqual(box.installs(),
                         ["apt-get install -y pipx", "pipx install ruff", "apt-get install -y clangd"])
        calls = box.calls()
        self.assertIn("sudo apt-get install -y pipx", calls)
        self.assertIn("sudo apt-get install -y clangd", calls)
        self.assertEqual([c for c in calls if c.startswith("sudo pipx")], [])

    def test_apt_keeps_an_existing_pipx(self):
        box = self.linux_box("apt-get")
        box.manager("pipx")
        result = box.run()
        self.assertSucceeded(result)
        self.assertEqual(box.installs(), ["pipx install ruff", "apt-get install -y clangd"])

    def test_dnf_packages(self):
        box = self.linux_box("dnf")
        result = box.run()
        self.assertSucceeded(result)
        self.assertEqual(box.installs(), ["dnf install -y ruff", "dnf install -y clang-tools-extra"])
        self.assertIn("sudo dnf install -y ruff", box.calls())
        self.assertIn("sudo dnf install -y clang-tools-extra", box.calls())

    def test_pacman_packages(self):
        box = self.linux_box("pacman")
        result = box.run()
        self.assertSucceeded(result)
        installs = box.installs()
        self.assertEqual(len(installs), 2, installs)
        for call, package in zip(installs, ("ruff", "clang")):
            self.assertRegex(call, r"^pacman -S")
            self.assertIn(package, call.split())
            self.assertIn("sudo " + call, box.calls())

    def test_root_installs_without_sudo(self):
        box = self.linux_box("dnf")
        box.user_id(0)
        result = box.run()
        self.assertSucceeded(result)
        self.assertEqual(box.installs(), ["dnf install -y ruff", "dnf install -y clang-tools-extra"])
        self.assertEqual([c for c in box.calls() if c.startswith("sudo")], [])

    def test_brew_installs_ruff_and_only_prints_the_clangd_command(self):
        box = self.linux_box("brew")
        box.uname("Darwin")
        result = box.run()
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertEqual(box.installs(), ["brew install ruff"])
        self.assertIn("brew install llvm", result.output)
        self.assertEqual([c for c in box.calls() if c.startswith("sudo")], [])

    def test_no_package_manager_prints_how_to_install(self):
        box = self.sandbox("sh")
        result = box.run()
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertSaysAbout(result, r"\bruff\b", r"\b(clangd|llvm)\b")

    def test_non_root_without_sudo_warns_with_the_command(self):
        cases = (("apt-get", (r"\bpipx\b", r"apt-get install -y clangd")),
                 ("dnf", (r"dnf install -y ruff", r"dnf install -y clang-tools-extra")),
                 ("pacman", (r"pacman -S.*\bruff\b", r"pacman -S.*\bclang\b")))
        for manager, commands in cases:
            with self.subTest(manager=manager):
                box = self.linux_box(manager, sudo=False)
                result = box.run()
                self.assertSucceeded(result)
                self.assertAsked(result, "ruff", "clangd")
                self.assertSaysAbout(result, *commands)
                self.assertEqual(box.installs(), [])

    def test_a_failing_manager_warns_with_the_command_and_continues(self):
        box = self.linux_box("dnf", fail=True)
        result = box.run()
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertEqual(box.installs(), ["dnf install -y ruff", "dnf install -y clang-tools-extra"])
        self.assertSaysAbout(result, r"dnf install -y ruff", r"dnf install -y clang-tools-extra")

    def test_a_failed_pipx_bootstrap_does_not_stop_the_clangd_offer(self):
        box = self.linux_box("apt-get", fail=True)
        result = box.run()
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertEqual(box.installs(), ["apt-get install -y pipx", "apt-get install -y clangd"])
        self.assertSaysAbout(result, r"\bpipx\b", r"apt-get install -y clangd")

    # --- stdin ------------------------------------------------------------------
    def test_a_manager_that_reads_stdin_cannot_eat_the_next_reply(self):
        cases = (("winget", "MINGW64_NT-10.0"), ("apt-get", "Linux"), ("dnf", "Linux"), ("pacman", "Linux"))
        for manager, system in cases:
            with self.subTest(manager=manager):
                box = self.linux_box(manager, drain=True)
                box.uname(system)
                result = box.run(stdin=b"y\nn\n")
                self.assertSucceeded(result)
                self.assertAsked(result, "ruff", "clangd")
                self.assertEqual([p for p in ("ruff", "clangd") if (box.bin / p).exists()], ["ruff"], box.calls())

    def hungry_vim(self, box):
        """A vim that reads all of its stdin, and says so when its stdin is closed."""
        box._script("vim", 'printf \'%s\\n\' "vim $*" >> "$FAKE_LOG"\n'
                           'if (: <&0) 2>/dev/null; then cat > /dev/null\n'
                           'else echo "vim saw a closed stdin" >> "$FAKE_LOG"; fi\n')

    def test_vim_cannot_swallow_the_answers(self):
        box = self.git_bash_box()
        self.hungry_vim(box)
        result = box.run(stdin=b"n\nn\n")
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertEqual(box.installs(), [])

    def test_vim_never_sees_a_closed_stdin(self):
        box = self.git_bash_box()
        self.hungry_vim(box)
        result = box.run(close_stdin=True)
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertNotIn("vim saw a closed stdin", box.calls())
        self.assertWingetCalls(box.installs(), "astral-sh.ruff", "LLVM.clangd")

    @unittest.skipIf(IS_WINDOWS, "Git Bash's /usr/bin always has a vim")
    def test_the_vim_install_cannot_swallow_the_answers(self):
        box = self.linux_box("apt-get")
        tools = box.root / "tools"
        tools.mkdir()
        for entry in os.listdir(FIXTURES / "tools"):
            if entry != "vim":
                os.symlink(FIXTURES / "tools" / entry, tools / entry)
        (box.bin / "vim").unlink()
        box._script("apt-get", 'printf \'%s\\n\' "apt-get $*" >> "$FAKE_LOG"\n'
                               'cat > /dev/null\n'
                               'printf \'#!/bin/sh\\nexit 0\\n\' > "${0%/*}/vim"\n'
                               'chmod +x "${0%/*}/vim"\n')
        env = box.env
        box.env = lambda: dict(env(), PATH=str(box.bin) + os.pathsep + str(tools))
        result = box.run(stdin=b"n\nn\n")
        self.assertSucceeded(result)
        self.assertAsked(result, "ruff", "clangd")
        self.assertEqual(box.installs(), ["apt-get install -y vim"])

    def test_apt_updates_the_package_lists_before_installing(self):
        box = self.linux_box("apt-get")
        result = box.run()
        self.assertSucceeded(result)
        calls = [c for c in box.calls() if c.startswith("apt-get")]
        self.assertEqual(calls, ["apt-get update", "apt-get install -y pipx",
                                 "apt-get update", "apt-get install -y clangd"])


@unittest.skipUnless(PS_SHELLS, "install.ps1 is the Windows installer")
class PowerShellInstallerTest(InstallerTest):
    def box(self, shell, *managers, **options):
        box = self.sandbox(shell)
        box.manager(*managers, **options)
        return box

    def assertInstalls(self, box, manager, *packages):
        calls = box.installs()
        self.assertEqual(len(calls), len(packages), calls)
        for call, package in zip(calls, packages):
            words = call.split()
            self.assertEqual(words[:2], [manager, "install"], call)
            self.assertIn(package, words)

    def assertWingetCalls(self, box, *ids):
        self.assertInstalls(box, "winget", *ids)
        for call, package in zip(box.installs(), ids):
            self.assertIn("--id %s " % package, call + " ")
            self.assertIn("-e", call.split())

    def test_eof_means_yes_and_winget_is_preferred(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "winget", "choco", "scoop")
                result = box.run(stdin=b"")
                self.assertSucceeded(result)
                self.assertAsked(result, "ruff", "clangd")
                out = result.output
                self.assertLess(out.index("Installing and updating plugins"), out.index(prompt("ruff")))
                self.assertLess(out.index(prompt("ruff")), out.index(prompt("clangd")))
                self.assertWingetCalls(box, "astral-sh.ruff", "LLVM.clangd")

    def test_empty_replies_mean_yes(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "winget")
                result = box.run(stdin=b"\r\n\r\n")
                self.assertSucceeded(result)
                self.assertAsked(result, "ruff", "clangd")
                self.assertWingetCalls(box, "astral-sh.ruff", "LLVM.clangd")

    def test_replies_starting_with_n_skip(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "winget")
                result = box.run(stdin=b"n\r\nNo\r\n")
                self.assertSucceeded(result)
                self.assertAsked(result, "ruff", "clangd")
                self.assertEqual(box.installs(), [])

    def test_each_reply_applies_to_its_own_program(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "winget")
                result = box.run(stdin=b"y\r\nn\r\n")
                self.assertSucceeded(result)
                self.assertAsked(result, "ruff", "clangd")
                self.assertWingetCalls(box, "astral-sh.ruff")

    def test_an_unrecognised_reply_skips(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "winget")
                result = box.run(stdin=b"q\r\nq\r\n")
                self.assertSucceeded(result)
                self.assertAsked(result, "ruff", "clangd")
                self.assertEqual(box.installs(), [])

    def test_when_it_cannot_prompt_the_default_is_yes(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "winget")
                result = box.run(noninteractive=True)
                self.assertSucceeded(result)
                self.assertAsked(result, "ruff", "clangd")
                self.assertWingetCalls(box, "astral-sh.ruff", "LLVM.clangd")

    def test_a_program_only_on_this_terminals_path_is_not_offered(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "winget")
                venv = box.root / "venv"
                venv.mkdir()
                (venv / "ruff.cmd").write_bytes(b"@exit /b 0\r\n")
                env = box.env
                box.env = lambda: dict(env(), PATH=str(venv) + os.pathsep + env()["PATH"])
                result = box.run(stdin=b"")
                self.assertSucceeded(result)
                self.assertAsked(result, "clangd")
                self.assertWingetCalls(box, "LLVM.clangd")

    def test_choco_is_used_without_winget(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "choco", "scoop")
                result = box.run()
                self.assertSucceeded(result)
                self.assertInstalls(box, "choco", "ruff", "llvm")

    def test_scoop_is_used_without_winget_or_choco(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "scoop")
                result = box.run()
                self.assertSucceeded(result)
                self.assertInstalls(box, "scoop", "ruff", "llvm")

    def test_a_program_on_path_is_not_offered(self):
        for present, missing, package in (("ruff", "clangd", "LLVM.clangd"), ("clangd", "ruff", "astral-sh.ruff")):
            with self.subTest(present=present):
                for shell in PS_SHELLS:
                    with self.subTest(shell=shell):
                        box = self.box(shell, "winget")
                        box.present(present)
                        result = box.run()
                        self.assertSucceeded(result)
                        self.assertAsked(result, missing)
                        self.assertWingetCalls(box, package)

    def test_second_run_changes_nothing(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "winget")
                first = box.run()
                self.assertSucceeded(first)
                self.assertAsked(first, "ruff", "clangd")
                calls, files = box.installs(), box.home_files()
                second = box.run()
                self.assertSucceeded(second)
                self.assertAsked(second)
                self.assertEqual(box.installs(), calls)
                self.assertEqual(box.home_files(), files)

    def test_no_package_manager_warns_and_exits_zero(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell)
                result = box.run()
                self.assertSucceeded(result)
                self.assertAsked(result, "ruff", "clangd")
                self.assertSaysAbout(result, r"\bruff\b", r"\b(clangd|llvm)\b")

    def test_a_failing_manager_warns_and_continues(self):
        for shell in PS_SHELLS:
            with self.subTest(shell=shell):
                box = self.box(shell, "winget", fail=True)
                result = box.run()
                self.assertSucceeded(result)
                self.assertAsked(result, "ruff", "clangd")
                self.assertWingetCalls(box, "astral-sh.ruff", "LLVM.clangd")
                self.assertSaysAbout(result, r"\bruff\b", r"\b(clangd|llvm)\b")


if __name__ == "__main__":
    unittest.main()
