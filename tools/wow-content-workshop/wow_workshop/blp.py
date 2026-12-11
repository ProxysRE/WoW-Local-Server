"""BLP2/DXT5 export using Pillow's BC3 encoder, with complete mip chains."""
import io
from pathlib import Path
import struct
from PIL import Image, ImageOps
from .common import digest, new_directory, save_json

HEADER=struct.Struct('<4sI4BII16I16I')
DATA_START=HEADER.size+1024


def encode(image):
    image=image.convert('RGBA')
    w,h=image.size
    if max(w,h)>4096 or min(w,h)<1 or w&(w-1) or h&(h-1):
        raise ValueError('BLP dimensions must be powers of two, at most 4096')
    levels=[];current=image
    while True:
        buffer=io.BytesIO();current.save(buffer,format='DDS',pixel_format='DXT5')
        dds=buffer.getvalue()
        if dds[:4]!=b'DDS ' or dds[84:88]!=b'DXT5':
            raise ValueError('Unexpected Pillow DDS encoder output')
        block=dds[128:]
        expected=((current.width+3)//4)*((current.height+3)//4)*16
        if len(block)!=expected:raise ValueError('Incomplete DXT5 level')
        levels.append(block)
        if current.size==(1,1):break
        current=current.resize((max(1,current.width//2),max(1,current.height//2)),Image.Resampling.LANCZOS)
    offsets=[0]*16;sizes=[0]*16;position=DATA_START
    for i,block in enumerate(levels):
        offsets[i]=position;sizes[i]=len(block);position+=len(block)
    return HEADER.pack(b'BLP2',1,2,8,7,1,w,h,*offsets,*sizes)+bytes(1024)+b''.join(levels)


def inspect(data):
    if len(data)<DATA_START:raise ValueError('Truncated BLP')
    magic,kind,encoding,alpha,alpha_encoding,mips,w,h,*values=HEADER.unpack_from(data)
    if (magic,kind,encoding,alpha,alpha_encoding,mips)!=(b'BLP2',1,2,8,7,1):
        raise ValueError('Expected workshop BLP2/DXT5')
    if not w or not h or max(w,h)>4096 or w&(w-1) or h&(h-1):raise ValueError('Invalid BLP dimensions')
    levels=[];offsets,sizes=values[:16],values[16:];position=DATA_START
    for i in range(max(w,h).bit_length()):
        size=((w+3)//4)*((h+3)//4)*16
        if offsets[i]!=position or sizes[i]!=size or position+size>len(data):
            raise ValueError('Invalid BLP mip range')
        # Independent Pillow decoder checks every stored level, including the alpha channel.
        single=bytearray(data)
        struct.pack_into('<II',single,12,w,h)
        struct.pack_into('<I',single,20,position)
        struct.pack_into('<I',single,84,size)
        with Image.open(io.BytesIO(single)) as decoded:
            decoded.load()
            if decoded.size!=(w,h):raise ValueError('BLP decode mismatch')
        levels.append(dict(width=w,height=h,offset=position,size=size))
        position+=size;w=max(1,w//2);h=max(1,h//2)
    if any(offsets[len(levels):]) or any(sizes[len(levels):]) or position!=len(data):
        raise ValueError('Unexpected BLP trailing data')
    return dict(format='BLP2',compression='DXT5',levels=levels)


def make_icon(source,output,size=64):
    if size not in (32,64,128,256):raise ValueError('Unsupported icon size')
    with Image.open(source) as image:
        image=ImageOps.exif_transpose(image).convert('RGBA')
        if image.width!=image.height:raise ValueError('Supply a square image; no silent crop')
        master=image.copy();small=image.resize((size,size),Image.Resampling.LANCZOS)
    data=encode(small);report=inspect(data)
    # Validate everything before creating outputs; existing output directories are refused.
    output=new_directory(output)
    master.save(output/'master.png');small.save(output/'preview.png')
    (output/'icon.blp').write_bytes(data)
    with Image.open(output/'icon.blp') as decoded:decoded.save(output/'decoded.png')
    from .style import icon_metrics
    for review_size in (32,64):
        master.resize((review_size,review_size),Image.Resampling.LANCZOS).save(output/('review-'+str(review_size)+'.png'))
    report['readability_review']={str(n):icon_metrics(master.resize((n,n),Image.Resampling.LANCZOS)) for n in (32,64)}
    report['style_verified']=False
    report.update(game_verified=False,source_sha256=digest(source),output_sha256=digest(output/'icon.blp'))
    save_json(output/'report.json',report)
    return report
