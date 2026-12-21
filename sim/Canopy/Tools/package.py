"""Pack project source and playable assets. Runtime caches and engine binaries stay local."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

parser = argparse.ArgumentParser()
parser.add_argument('--output', type=Path, required=True)
args=parser.parse_args()
root=Path(__file__).resolve().parents[1]
files=[root/name for name in ('.gitignore','Canopy.command','Canopy.uproject','Config/DefaultEngine.ini','LICENSE-SO101','README.md')]
for folder in ['Content','Data','Source','Tools']:
    files.extend(path for path in sorted((root/folder).rglob('*')) if path.is_file()
                 and path.suffix in {'.geo','.stl','.glb','.py','.h','.cpp','.cs','.uasset'})
with ZipFile(args.output,'w',compression=ZIP_DEFLATED) as archive:
    for path in files:
        archive.write(path,'Canopy/'+str(path.relative_to(root)))
with ZipFile(args.output) as archive:
    assert archive.testzip() is None
    assert archive.getinfo('Canopy/Canopy.command').external_attr >> 16 & 0o111
    print(len(archive.namelist()),'files verified')
