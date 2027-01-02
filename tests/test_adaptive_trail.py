"""Check local adaptation, timing and the actual background-video route."""
import shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import adaptive_trail as adaptive
import overlay

class LocalContrast(unittest.TestCase):
    def test_same_stroke_across_wall(self):
        src=Image.new('RGB',(384,216),(24,44,76))
        src.paste((223,222,210),(192,0,384,216))
        dst=Image.new('RGBA',src.size)
        overlay.paint(dst,[(32,107,351,107,5,228)],src)
        a=np.asarray(dst)
        self.assertLess(int(a[107,265,2]),int(a[107,110,2])-40)
        self.assertGreater(int(a[112,265,3]),int(a[112,110,3])+65)
        self.assertEqual(int(a[5,265,3]),0)
        self.assertTrue(np.all(a[107,64:320,3]>160))
        self.assertEqual(src.getpixel((259,107)),(223,222,210))

    def test_lamp_and_gradual_change(self):
        a=Image.new('RGB',(400,180),(36,51,72))
        a.putpixel((200,90),(255,255,255))
        b=Image.new('RGBA',a.size)
        overlay.paint(b,[(100,90,300,90,5,220)],a)
        np.testing.assert_allclose(b.getpixel((200,90)),b.getpixel((180,90)),atol=2)
        rgb,_=adaptive.palette(np.arange(256))
        self.assertLessEqual(abs(np.diff(rgb.astype(float),axis=0)).max(),2)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'ffmpeg and ffprobe')
    def test_real_frames(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'test.mp4'
            f=np.full((12,96,160,3),35,'u1');f[6:]=232
            subprocess.run(['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','160x96',
                            '-r','60','-i','-','-c:v','libx264','-pix_fmt','yuv420p',p],input=f.tobytes(),check=True)
            doc=dict(width=160,height=96,frames=12,fps='60',hide_trails=[[10,12]],
                     shots=[dict(kind='normal',points=[[j,.1+j*.07,.5]for j in range(12)])])
            frames=list(overlay.frames(doc,background=p))
            self.assertEqual(len(frames),12)
            self.assertFalse(frames[11].getbbox())
            self.assertTrue(frames[8].getbbox())
            with self.assertRaises(ValueError):
                list(overlay.frames(dict(doc,fps='30'),background=p))

if __name__=='__main__':unittest.main()
