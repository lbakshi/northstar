"""Seeded private tabletop renderer. Only JPEGs enter the image estimator."""
from dataclasses import dataclass
from math import cos, radians, sin

import cv2 as cv
import numpy as np

from interfaces.observations.camera import Camera


@dataclass(frozen=True)
class _Face:
    identity: int
    origin: tuple
    across: tuple
    down: tuple
    texture: np.ndarray


def _paint(rng, width, height, base, motif):
    image = np.full((height, width, 3), base, np.uint8)
    # Printed paper has fixed, multi-scale grain. Independent per-frame noise
    # would erase the correspondences between small, otherwise pale details.
    fibers = rng.normal(0, 1, (height, width)).astype(np.float32)
    grain = 7*fibers + 13*cv.resize(fibers[::4, ::4], (width, height))
    ink = tuple(max(0, int(c) - 75) for c in base)
    for _ in range(width * height // 1600):
        x, y = int(rng.integers(10, width-10)), int(rng.integers(10, height-10))
        color = tuple(int(v) for v in rng.integers(60, 220, 3))
        cv.circle(image, (x, y), int(rng.integers(2, 8)), color, 1, cv.LINE_AA)
        if rng.random() < .35:
            cv.line(image, (x-5,y+4), (x+8,y-3), ink, 1, cv.LINE_AA)
    cv.rectangle(image, (9,9), (width-10,height-10), ink, 4, cv.LINE_AA)
    if motif == "front":
        cv.ellipse(image, (width//2,height//2), (width//4,height//3),
                   -16, 0, 360, (54,149,236), 14, cv.LINE_AA)
        cv.putText(image, "A", (width//2-55,height//2+45),
                   cv.FONT_HERSHEY_DUPLEX, 3.5, (20,70,103), 7, cv.LINE_AA)
    elif motif == "stripe":
        for x in range(20,width,70):
            cv.line(image, (x,25), (x+45,height-25), (34,125,201), 11, cv.LINE_AA)
    elif motif == "table":
        for y in range(50,height,95):
            cv.line(image, (10,y), (width-10,y+int(rng.integers(-18,19))),
                    (83,133,157), 3, cv.LINE_AA)
    elif motif == "object":
        for i in range(4):
            x = int(width*(i+1)/5)
            cv.circle(image, (x,height//2), 26, (60,188,217), -1, cv.LINE_AA)
            cv.circle(image, (x,height//2), 30, (55,107,139), 4, cv.LINE_AA)
    elif motif == "back":
        cv.putText(image, "ORBIT", (35,height//2), cv.FONT_HERSHEY_DUPLEX,
                   2.0, (69,107,148), 5, cv.LINE_AA)
    return np.clip(image.astype(np.float32) + grain[:, :, None], 0, 255).astype(np.uint8)


class Tabletop:
    """Finite textured surfaces with a yawed box and a partly hidden object."""

    FACE_NAMES = {
        0: "empty", 1: "tabletop", 2: "patterned box front",
        3: "patterned box side", 4: "patterned box top",
        5: "second object front", 6: "second object side",
        7: "occluder", 8: "backdrop",
    }

    def __init__(self, seed: int):
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError("Expected a 32-bit unsigned seed")
        rng = np.random.default_rng(seed)
        faces = []
        # Elevate the virtual observer by lowering the entire scene.
        elevation = np.random.default_rng(seed).uniform(.35, .58)

        def add(identity, origin, across, down, dims, base, motif):
            faces.append(_Face(identity, tuple(np.subtract(origin, (0, elevation, 0))), tuple(across), tuple(down),
                               _paint(rng, *dims, base, motif)))

        add(1, (-5.5,1.65,2.2), (11,0,0), (0,0,6.4),
            (1100,640), (171,194,206), "table")
        add(8, (-3,-2.15,8.25), (6,0,0), (0,3.8,0),
            (720,456), (202,215,224), "back")
        theta = radians(float(rng.uniform(20,31)))
        ct, st = cos(theta), sin(theta)
        bx = float(-.36+rng.uniform(-.17,.17))
        bz = float(4.05+rng.uniform(-.18,.18))
        width, extent, height = 1.95, 1.1, 1.68
        top = 1.65-height

        def box(x,y,z):
            return (bx+ct*x+st*z, y, bz-st*x+ct*z)

        def span(a,b):
            return tuple(np.subtract(b,a))

        front = box(-width/2,top,-extent/2)
        add(2, front, span(front,box(width/2,top,-extent/2)),
            span(front,box(-width/2,1.65,-extent/2)),
            (600,500), (116,182,224), "front")
        side = box(width/2,top,-extent/2)
        add(3, side, span(side,box(width/2,top,extent/2)),
            span(side,box(width/2,1.65,-extent/2)),
            (360,500), (147,205,231), "stripe")
        roof = box(-width/2,top,-extent/2)
        add(4, roof, span(roof,box(width/2,top,-extent/2)),
            span(roof,box(-width/2,top,extent/2)),
            (550,330), (158,204,228), "stripe")
        ox = float(1.28+rng.uniform(-.18,.18))
        oz = float(5.55+rng.uniform(-.20,.20))
        add(5, (ox-.75,-.42,oz-.32), (1.5,0,0), (0,2.07,0),
            (410,530), (180,164,195), "object")
        add(6, (ox+.75,-.42,oz-.32), (0,0,.64), (0,2.07,0),
            (230,530), (179,180,205), "object")
        cx = float(-1.40+rng.uniform(-.20,.20))
        add(7, (cx-.42,-.52,3.55), (.84,0,0), (0,2.17,0),
            (240,480), (131,204,172), "stripe")
        self._faces = tuple(faces)

    @staticmethod
    def _rotation(yaw_deg, pitch_deg, roll_deg):
        angles = (yaw_deg,pitch_deg,roll_deg)
        if any(type(a) not in (int,float) or not np.isfinite(a) or abs(a)>30 for a in angles):
            raise ValueError("Camera angle outside the virtual scene")
        yaw,pitch,roll = map(radians,angles)
        cy,sy,cp,sp,cr,sr = cos(yaw),sin(yaw),cos(pitch),sin(pitch),cos(roll),sin(roll)
        return (np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]]) @
                np.array([[1,0,0],[0,cp,sp],[0,-sp,cp]]) @
                np.array([[cr,-sr,0],[sr,cr,0],[0,0,1]]))

    def reference(self, lens: Camera, xyz, yaw_deg=0, pitch_deg=0, roll_deg=0):
        """Evaluator-only BGR image, camera-Z depth, and face IDs; zero means gap."""
        if not isinstance(lens,Camera) or any(lens.distortion):
            raise ValueError("Expected an undistorted virtual pinhole camera")
        camera = np.asarray(xyz,dtype=float)
        if camera.shape!=(3,) or not np.isfinite(camera).all() or np.any(np.abs(camera)>4):
            raise ValueError("Camera position outside the virtual scene")
        rotation = self._rotation(yaw_deg,pitch_deg,roll_deg)
        image = np.full((lens.height,lens.width,3),(30,38,48),np.uint8)
        depth = np.full((lens.height,lens.width),np.inf,np.float32)
        ids = np.zeros((lens.height,lens.width),np.uint8)
        columns = (np.arange(lens.width,dtype=np.float32)-lens.cx)/lens.fx
        rows = (np.arange(lens.height,dtype=np.float32)-lens.cy)/lens.fy
        ray_x = rotation[0,0]*columns[None,:]+rotation[0,1]*rows[:,None]+rotation[0,2]
        ray_y = rotation[1,0]*columns[None,:]+rotation[1,1]*rows[:,None]+rotation[1,2]
        ray_z = rotation[2,0]*columns[None,:]+rotation[2,1]*rows[:,None]+rotation[2,2]
        for face in self._faces:
            origin = np.asarray(face.origin)
            across,down = np.asarray(face.across),np.asarray(face.down)
            normal = np.cross(across,down)
            corners = np.array([origin,origin+across,origin+across+down,origin+down])
            local = (corners-camera) @ rotation
            if (local[:,2]<=.05).any():
                continue
            target = np.stack((lens.fx*local[:,0]/local[:,2]+lens.cx,
                               lens.fy*local[:,1]/local[:,2]+lens.cy),axis=1).astype(np.float32)
            h,w = face.texture.shape[:2]
            source = np.float32([[0,0],[w-1,0],[w-1,h-1],[0,h-1]])
            matrix = cv.getPerspectiveTransform(source,target)
            tile = cv.warpPerspective(face.texture,matrix,(lens.width,lens.height))
            mask = cv.warpPerspective(np.ones((h,w),np.uint8),matrix,
                                      (lens.width,lens.height),flags=cv.INTER_NEAREST)
            denominator = normal[0]*ray_x+normal[1]*ray_y+normal[2]*ray_z
            with np.errstate(divide="ignore",invalid="ignore"):
                candidate = np.float32(np.dot(normal,origin-camera)/denominator)
            visible = (mask>0)&np.isfinite(candidate)&(candidate>.05)&(candidate<depth)
            image[visible],depth[visible],ids[visible] = (
                tile[visible],candidate[visible],face.identity)
        depth[~np.isfinite(depth)] = 0
        return image,depth,ids

    def view(self,lens: Camera,xyz,yaw_deg=0,pitch_deg=0,roll_deg=0) -> bytes:
        image,_,_ = self.reference(lens,xyz,yaw_deg,pitch_deg,roll_deg)
        ok,encoded = cv.imencode(".jpg",image,[cv.IMWRITE_JPEG_QUALITY,92])
        if not ok:
            raise RuntimeError("Could not encode synthetic camera frame")
        return encoded.tobytes()
