"""Offline coding workspace. No pilot socket, network, secrets or hardware."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def experiment(script: str) -> str:
    """Write and test disposable skills in /work using a POSIX shell. No network or devices."""
    node = next((ROOT / 'env/lib').glob('python*/site-packages/playwright/driver/node'))
    command = [
        '/usr/bin/nice', '-n', '15', '/usr/bin/timeout', '-k', '2', '35',
        '/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session',
        '--clearenv', '--setenv', 'LD_LIBRARY_PATH', '/usr/lib/aarch64-linux-gnu/blas:/usr/lib/aarch64-linux-gnu/lapack', '--ro-bind', '/usr', '/usr', '--symlink', 'usr/bin', '/bin',
        '--symlink', 'usr/lib', '/lib', '--proc', '/proc', '--dev', '/dev',
        '--tmpfs', '/tmp', '--ro-bind', str(ROOT/'lab'), '/lab',
        '--ro-bind', str(node), '/tools/node',
        '--ro-bind', str(ROOT/'frames'), '/frames',
        '--bind', str(ROOT/'workspace'), '/work', '--chdir', '/work',
        '--setenv', 'PATH', '/tools:/usr/bin', '--setenv', 'HOME', '/tmp',
        '--setenv', 'PYTHONPATH', '/work:/lab', '--setenv', 'OPENBLAS_NUM_THREADS', '1',
        '--setenv', 'PYTHONDONTWRITEBYTECODE', '1', '--setenv', 'LANG', 'C.UTF-8',
        '/bin/sh', '-eu', '-c', 'ulimit -f 32768; ulimit -t 24; '+script,
    ]
    with tempfile.TemporaryFile() as log:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT, timeout=42)
        log.seek(0)
        return f"exit {result.returncode}\n" + log.read(12000).decode(errors='replace')
