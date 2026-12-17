"""Pure calibration and foreground tests using a known 2 px/mm reference."""
from pathlib import Path
import os,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reference import analyze,measure
from PIL import Image
im=Image.new('RGB',(1200,1400),'white')
im.paste((33,122,136),(200,100,1000,1200))
assert analyze(im,'flat')['height_cm'] is None
assert analyze(im,'worn',scale=(200,10))['height_cm'] is None
for kind in ['flat','paper']:
    assert analyze(im,kind,scale=(200,10))['height_cm']==55
    assert analyze(im,kind,'manual',[200,100,1000,1200],(200,10))['width_cm']==40
for box,scale in [([2,0,1,1],None),([1,1,22,22],(0,10)),([0,0,10000,300],None)]:
    try:measure(im.size,'flat',box,scale)
    except ValueError:pass
    else:raise AssertionError(box)
if os.getenv('LILIPLI_U2NETP'):
    for method in ('model','hybrid'):
        answer=analyze(im,'flat',method,scale=(200,10),model=os.getenv('LILIPLI_U2NETP'))
        print(method,answer)
        assert abs(answer['height_cm']-55)<1
print('PASS reference, calibration, refusal to infer scale')
