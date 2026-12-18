"""Small CPU-only surrogate. Never used to generate or validate a garment mesh."""
from pathlib import Path
import json,sys

def features(body,fabric,length):
    x=(length-57)/18
    z=(body-79)/11 if body else 0
    f=float(fabric=='firm')
    return [1,x,z,f,x*x,z*z,x*z,x*f,z*f,float(body==0),x*float(body==0)]

def predict(body,fabric,length):
    if (body!=0 and not 68<=body<=90) or fabric not in ('firm','soft') or not 40<=length<=75:
        raise ValueError('outside model bounds')
    model=json.loads(Path(__file__).with_name('hem-model.json').read_text())
    return sum(a*b for a,b in zip(model['coefficients'],features(body,fabric,length)))

if __name__=='__main__':print(predict(int(sys.argv[1]),sys.argv[2],int(sys.argv[3])))
