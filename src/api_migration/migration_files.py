"""Bounded portable byte inventories for the local candidate workflow."""
import os
import stat
from pathlib import Path
from .jsonio import ContractError, canonical, digest
from .snapshot import tree_digest, safe_relative

EXCLUDED = {'.git', '.runs', '.venv', '.venv-approvals', '__pycache__',
            '.pytest_cache', 'node_modules', '.gitignore', '.gitattributes', '.github'}


def inventory(root, max_files=5000, max_bytes=64*1024*1024):
    root = Path(root).absolute()
    result = {}
    total = 0
    def visit(directory, prefix=''):
        nonlocal total
        info = directory.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0) & 1024:
            raise ContractError('Links and reparse points are forbidden')
        before = (info.st_mtime_ns, info.st_ctime_ns)
        for path in sorted(directory.iterdir()):
            if path.name in EXCLUDED:
                continue
            relative = prefix + path.name
            safe_relative(relative)
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0) & 1024:
                raise ContractError('Links and reparse points are forbidden')
            if stat.S_ISDIR(info.st_mode):
                visit(path, relative+'/')
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                if len(result)>=max_files or info.st_size>16*1024*1024:
                    raise ContractError('Snapshot file limit exceeded')
                with path.open('rb') as stream:
                    data = stream.read(16*1024*1024+1)
                    after = os.fstat(stream.fileno())
                # Python 3.12 Windows stat/fstat disagree on legacy st_ctime;
                # use their explicit birthtime identity there, ctime on POSIX.
                identity = lambda value: (value.st_dev,value.st_ino,value.st_size,value.st_mtime_ns,
                    value.st_birthtime_ns if os.name=='nt' else value.st_ctime_ns)
                if identity(info)!=identity(after) or identity(path.lstat())!=identity(after) or len(data)!=info.st_size:
                    raise ContractError('File changed during snapshot')
                total += len(data)
                if total>max_bytes:
                    raise ContractError('Snapshot byte limit exceeded')
                result[relative] = data
            else:
                raise ContractError('Only non-hardlinked regular files are supported')
        after = directory.stat()
        if before != (after.st_mtime_ns,after.st_ctime_ns):
            raise ContractError('Directory changed during snapshot')
    visit(root)
    return result


def manifest(files):
    return [{'path':p,'sha256':digest(data),'bytes':len(data)} for p,data in sorted(files.items())]


def identity(files):
    return tree_digest(files.items())


def write_tree(root, files):
    root = Path(root)
    root.mkdir(mode=0o700)
    for name,data in sorted(files.items()):
        safe_relative(name)
        path = root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as stream:
            stream.write(data)


def write_json(path, value):
    with Path(path).open('xb') as stream:
        stream.write(canonical(value)+b'\n')


def require_external_output(repo, output):
    repo,output = Path(repo).resolve(),Path(output).absolute()
    if output.resolve().is_relative_to(repo) or repo.is_relative_to(output.resolve()):
        raise ContractError('Output must be outside and not contain the repository')
    if output.exists():
        raise ContractError('Refusing existing output')
    return output
