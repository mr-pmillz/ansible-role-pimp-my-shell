"""Render the role's shell and tmux files without touching real user settings."""

import os
from pathlib import Path
import pwd
import shutil
import subprocess
import tempfile

import yaml


def check_configs(root: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    (root / "templates").symlink_to(repo / "templates")
    # Keep the actual template tasks and Zsh lookup, skipping network installers.
    tasks = []
    for name in ("ohmyzsh", "ohmytmux", "main"):
        for task in yaml.safe_load((repo / f"tasks/{name}.yml").read_text()):
            if task.get("register") == "pimp_my_shell_brew_zsh":
                # Probe only the temporary Homebrew tree, even on a real Mac.
                stat = task["ansible.builtin.stat"]
                stat["path"] = str(root) + stat["path"]
                tasks.append(task)
            elif "ansible.builtin.template" in task:
                tasks.append(task)

    brew_zsh = root / "opt/homebrew/bin/zsh"
    brew_zsh.parent.mkdir(parents=True)
    brew_zsh.symlink_to(shutil.which("zsh"))
    cases = [
        ("Debian", "amd64", "/usr/bin/zsh"),
        ("Darwin", "arm64", "/opt/homebrew/bin/zsh"),
        ("Darwin", "amd64", "/bin/zsh"),  # No Homebrew Zsh installed
    ]
    plays = []
    for family, arch, _ in cases:
        home = root / f"{family}-{arch}"
        (home / ".oh-my-zsh/custom").mkdir(parents=True)
        plays.append({
            "hosts": "localhost", "connection": "local", "gather_facts": False,
            "vars_files": [str(repo / "defaults/main.yml"), str(repo / "vars/main.yml")],
            "vars": {
                "ansible_facts": {
                    "os_family": family, "env": {"HOME": str(home)},
                    "user_id": pwd.getpwuid(os.getuid()).pw_name, "user_gid": os.getgid(),
                },
                "pimp_my_shell_arch": arch,
            },
            "tasks": tasks,
        })

    playbook = root / "configs.yml"
    playbook.write_text(yaml.safe_dump(plays, sort_keys=False))
    for rerun in (False, True):
        result = subprocess.run(
            ["ansible-playbook", str(playbook)], capture_output=True, text=True,
            env={**os.environ, "ANSIBLE_HOME": str(root / "ansible")},
        )
        assert result.returncode == 0, result.stdout + result.stderr
        if rerun:
            assert "changed=0 " in result.stdout, result.stdout

    for family, arch, shell in cases:
        home = root / f"{family}-{arch}"
        aliases = home / ".oh-my-zsh/custom/aliases.zsh"
        bashrc = home / ".bashrc"
        subprocess.run(["bash", "-n", str(bashrc)], check=True)
        tmux = (home / ".tmux.conf.local").read_text()
        assert f'set -g default-shell "{shell}"' in tmux
        clipboard = "pbcopy" if family == "Darwin" else "xclip"
        for key in ("Enter", "MouseDragEnd1Pane"):
            assert f'{key} send-keys -X copy-pipe-and-cancel "{clipboard}' in tmux
        alias = subprocess.check_output(
            ["zsh", "-f", "-c", 'source "$1"; print -r -- "$aliases[clp]"', "test", str(aliases)],
            text=True,
        ).strip()
        assert alias == ("pbcopy" if family == "Darwin" else "xclip -selection c -r")
        if family == "Darwin":
            rendered = aliases.read_text() + tmux + bashrc.read_text()
            for linux in ("xclip", "ip --color", "ip addr show", "ip -4", "/usr/bin/zsh"):
                assert linux not in rendered, linux
            assert "ifconfig" in tmux and "ifconfig" in bashrc.read_text()
            prefix = "/opt/homebrew" if arch == "arm64" else "/usr/local"
            assert f"{prefix}/bin" in bashrc.read_text()
            # Source the interactive prompt with a nonstandard interface and VPN.
            probe = """
ifconfig() {
    cat <<'OUTPUT'
lo0: flags=8049
    inet 127.0.0.1 netmask 0xff000000
en2: flags=8863
    inet6 fe80::abcd
    inet 192.0.2.20 netmask 0xffffff00
utun6: flags=8051
    inet 10.0.0.7 --> 10.0.0.7 netmask 0xffffffff
OUTPUT
}
source "$HOME/.bashrc"
printf '%s' "$IP"
"""
            result = subprocess.run(
                ["bash", "--noprofile", "--norc", "-ic", probe],
                env={"HOME": str(home), "TERM": "xterm", "PATH": "/usr/bin:/bin"},
                text=True, capture_output=True, check=True,
            )
            assert result.stdout == "en2: 192.0.2.20 utun6: 10.0.0.7", result
        else:
            assert "ip --color=auto" in aliases.read_text() and "ip addr show" in tmux
        print(f"PASS: {family} {arch} shell and tmux configuration", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="pimp-my-shell-configs-") as directory:
        check_configs(Path(directory))
