"""Run via freecadcmd using XIAO_STEP and XIAO_FCSTD environment variables."""
import os
import FreeCAD as App, Part
from pathlib import Path
src=Path(os.environ['XIAO_STEP']).resolve(strict=True)
dst=Path(os.environ['XIAO_FCSTD']).resolve()
if dst.exists() or dst.suffix.lower()!='.fcstd':raise ValueError(dst)
doc=App.newDocument('Module')
Part.insert(str(src),doc.Name)
doc.recompute()
if not doc.Objects:raise ValueError('STEP import failed')
if len(doc.Objects)==1 and len(doc.Objects[0].Shape.Solids)>1:
    original=doc.Objects[0]
    shapes=original.Shape.childShapes()
    for i,shape in enumerate(shapes):
        item=doc.addObject('Part::Feature','Part%04d'%i);item.Shape=shape
    if shapes:doc.removeObject(original.Name)
doc.recompute()
count=sum(len(o.Shape.Solids) for o in doc.Objects if hasattr(o,'Shape'))
if not count:raise ValueError('empty model')
doc.saveAs(str(dst));App.closeDocument(doc.Name)
test=App.openDocument(str(dst))
if sum(len(o.Shape.Solids) for o in test.Objects if hasattr(o,'Shape'))!=count:raise ValueError('FCStd roundtrip failed')
print('FCSTD VERIFIED',len(test.Objects),count)
App.closeDocument(test.Name)
