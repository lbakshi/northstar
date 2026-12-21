"""Optional source refresh. The game already includes processed assets."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

source = Path(__file__).resolve().parents[1] / 'Saved/source'
source.mkdir(parents=True,exist_ok=True)
urls = {}
for name in ['fern_02','rock_moss_set_01','tree_stump_01','fir_tree_01','pine_bark','forest_ground_04']:
    with urlopen('https://api.polyhaven.com/files/'+name) as r:
        data=json.load(r)
    if name in ['fern_02','rock_moss_set_01','tree_stump_01']:
        model=data['gltf']['1k']['gltf']
        urls[name+'.gltf']=model['url']
        for key,v in model['include'].items():
            if key.endswith('.bin') or '_diff_' in key:
                urls[Path(key).name]=v['url']
    size='2k' if name in ['pine_bark','forest_ground_04'] else '1k'
    if name not in ('fern_02','fir_tree_01'):
        urls[name+'_n.jpg']=data['nor_dx'][size]['jpg']['url']
    if size=='2k':
        urls[name+'_Diffuse.jpg']=data['Diffuse'][size]['jpg']['url']
    for k in {'fern_02':['Alpha'],'fir_tree_01':['twig_alpha','twig_diff']}.get(name,[]):
        urls[name+'_'+k+'.jpg']=data[k][size]['jpg']['url']

def get(item):
    name,url=item
    with urlopen(url) as r:
        (source/name).write_bytes(r.read())

with ThreadPoolExecutor(4) as pool:
    list(pool.map(get,urls.items()))
