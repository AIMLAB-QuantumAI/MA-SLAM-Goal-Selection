import numpy as np
from PIL import Image, ImageChops
from scripts.task154_posttraining import _save_gif

def test_decision_frames_produce_visible_agent_motion(tmp_path):
    grid=np.zeros((34,50),dtype=np.int8)
    first=np.array([[5,5],[20,20]])
    second=np.array([[9,5],[19,20]])
    path=tmp_path/'playback.gif'
    _save_gif(path,[(grid,first,0,.1),(grid,second,1,.2)])
    gif=Image.open(path)
    assert gif.n_frames==2 and gif.width>=300 and gif.height>34*6
    a=gif.convert('RGB'); gif.seek(1); b=gif.convert('RGB')
    assert ImageChops.difference(a,b).getbbox() is not None
    assert gif.info['duration']==180
