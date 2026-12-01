"""Stage the native plugin and generate its small raster icons for Elgato CLI."""
from pathlib import Path
import shutil
import struct
import sys
import zlib

PLUGIN="io.sunny4lab.pulselighting.sdPlugin"


def make_icon(path,size):
    def chunk(name,value):
        return struct.pack(">I",len(value))+name+value+struct.pack(">I",zlib.crc32(name+value))
    rows=bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            stem=size*.22<=x<=size*.32 and size*.2<=y<=size*.8
            loop=(size*.32<x<=size*.7 and size*.2<=y<=size*.52
                  and (x>=size*.6 or y<=size*.29 or y>=size*.43))
            rows.extend((87,216,197) if stem or loop else (21,30,42))
    header=struct.pack(">IIBBBBB",size,size,8,2,0,0,0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+chunk(b"IDAT",zlib.compress(rows))+chunk(b"IEND",b""))


def stage(root):
    source=Path(__file__).resolve().parents[1]/"integrations"/PLUGIN
    target=Path(root)/PLUGIN
    shutil.copytree(source,target,dirs_exist_ok=True)
    for name,size in (("icon",20),("category",28),("state",72),("plugin",144)):
        make_icon(target/f"{name}.png",size)
        make_icon(target/f"{name}@2x.png",size*2)
    return target


if __name__=="__main__":
    print(stage(sys.argv[1]))
