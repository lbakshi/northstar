import unreal as u
from pathlib import Path
tools=u.AssetToolsHelpers.get_asset_tools()
tasks=[]
for f in (Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir()))/'Data').iterdir():
    if f.suffix not in ['.jpg','.png']:continue
    t=u.AssetImportTask()
    t.filename=str(f)
    t.destination_path='/Game/Surfaces'
    t.automated=True
    t.replace_existing=True
    t.save=True
    tasks.append(t)
tools.import_asset_tasks(tasks)
for t in tasks:
    for path in t.imported_object_paths:
        tex=u.load_asset(path)
        normal=Path(t.filename).stem.endswith('N')
        tex.set_editor_property('srgb',not normal)
        tex.set_editor_property('compression_settings',u.TextureCompressionSettings.TC_NORMALMAP if normal else u.TextureCompressionSettings.TC_DEFAULT)
        u.EditorAssetLibrary.save_loaded_asset(tex)
