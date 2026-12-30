"""Render the current folder's lyric video."""
import argparse
from PIL import Image
from common import FPS, OUT, audio_duration, total_frames, out_final
from render import Scene, render, verify
import timing

def main():
    cli=argparse.ArgumentParser()
    sub=cli.add_subparsers(dest='command',required=True)
    sub.add_parser('timing').add_argument('--force',action='store_true')
    sub.add_parser('plan')
    sub.add_parser('still').add_argument('times',nargs='+',type=float)
    preview=sub.add_parser('preview')
    preview.add_argument('start',type=float)
    preview.add_argument('end',type=float)
    sub.add_parser('render')
    sub.add_parser('verify')
    args=cli.parse_args()
    if args.command=='timing':
        for w in timing.run(args.force): print(w['word'],w['onset_s'],w['end_s'])
    elif args.command=='verify': verify(out_final(),total_frames(),audio_duration())
    elif args.command=='render': print(render())
    elif args.command=='preview': print(render(round(args.start*FPS),round(args.end*FPS),preview=True))
    else:
        scene=Scene()
        if args.command=='plan':
            for w in scene.words: print(w['word'],w['onset_s'],w['frame_start'],w['frame_complete'])
        else:
            OUT.mkdir(exist_ok=True)
            for t in args.times:
                Image.fromarray(scene.frame(min(total_frames()-1,max(0,round(t*FPS))))).save(OUT/f'still_{t:.2f}s.png')
if __name__=='__main__': main()
