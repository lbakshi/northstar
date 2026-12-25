"""Astra's private wrist observations. No commands or task state are stored."""

from hashlib import sha256
import math
import os
from pathlib import Path
import secrets

import numpy as np

from coordination.astra.environment_match import recognize
from .astra_peer import ARM, HOST
from . import dense_surface, surface_preview
from .environment_library import EnvironmentLibrary
from .scene_evidence import evidence
from .scene_store import SceneStore
from .wrist_geometry import WristGeometry, triangulate_pair


ROOT = Path(__file__).resolve().parents[2]
FRAME = "nominal_arm_base_mm"


def bench_store(root):
    # Include the actual nominal joint, mount, optical and link descriptions.
    # A relocated bench can use a new workspace even with the same follower.
    fingerprint = sha256(b"wrist-pinhole-160x120-53.5-v1")
    for relative in ("sim/so101/twin/bench-v1.json", "sim/so101/planning/bench-v1.json",
                     "sim/skyarm/upstream/arm.xml", "adapters/vision/wrist-v1.json"):
        fingerprint.update((ROOT / relative).read_bytes())
    return SceneStore(root, workspace=os.getenv("NORTHSTAR_WORKSPACE", HOST),
                      device_id=ARM, calibration=fingerprint.hexdigest())


def _cell(row, size):
    return tuple(round(v / size) for v in row[:3])


def _appearance(view, point):
    """Check projected appearance, never promoting a color match to depth."""
    pixel = view.project(point[:3])
    if pixel is None:
        return "outside"
    x, y = (round(v) for v in pixel[:2])
    nearby = view.rgb[max(0, y-2):y+3, max(0, x-2):x+3].astype(float)
    error = np.linalg.norm(nearby - point[3:6], axis=2).min()
    if error > 85:
        return "disputed"
    return "compatible" if error < 36 else "uncertain"


def _merge(rows):
    spacing = 5
    while True:
        merged = {_cell(row, spacing): row for row in rows}
        if len(merged) <= 4096:
            return list(merged.values())
        spacing *= 2


class TaskScene:
    """One ordered sequence of real or simulated decision and feedback pairs."""

    def __init__(self, *, physical, root=None, publish=None):
        self.geometry = WristGeometry()
        self.physical = physical
        self.store = bench_store(root) if physical and root is not None else None
        self.publish = publish if physical else None
        self.library = EnvironmentLibrary(root, self.store.identity) if self.store else None
        self.heads = self.library.heads() if self.library else {}
        self.conflicts = self.library.conflicts() if self.library else set()
        self.candidates = {k: rows for k, (_, rows) in self.heads.items() if rows}
        self.new_id = None
        self.surface = None
        self.surface_environment = None
        self.rows = []
        if self.store and not self.conflicts:
            if not self.heads:
                self.rows = self.store.load()
            elif len(self.candidates) == 1:
                self.rows = next(iter(self.candidates.values()))
        self.observations = []
        self.recognition = dict(status="inconclusive", environment=None, confidence=0.)
        self.reference = None
        self.practice_reference = None
        self.last = None
        self.disputed = 0
        self.summary = None
        self.patches = []
        self.groups = []
        self.retry_publication = False

    def _display_surface(self, ref, view, chosen, matched):
        """Preview independently of sparse landmarks. Only bind to an identified map."""
        if not self.library or self.conflicts or ref is None:
            return
        if matched and not chosen:
            # An inconclusive identity cannot carry geometry across maps.
            self.surface = None
            self.surface_environment = None
            surface_preview.show(self.library, None)
            return
        if chosen and chosen != self.surface_environment:
            # A fresh preview may precede the first recognized pair. Never
            # carry a different environment's mesh into a new identification.
            if self.surface_environment is not None:
                self.surface = None
            parent = self.heads.get(chosen)
            old = self.library.surface(parent[0]) if parent else None
            self.surface = dense_surface.combine(old, self.surface, view)
            self.surface_environment = chosen
        if (self.last is not None and np.array_equal(self.last.eye, view.eye)
                and np.array_equal(self.last.axes, view.axes)):
            return
        fresh = dense_surface.reconstruct(ref, view)
        if fresh:
            self.surface = dense_surface.combine(self.surface, fresh, view)
            try:
                surface_preview.show(self.library, self.surface)
            except OSError:
                # A failed transient preview must not remove durable history.
                pass

    def _support(self, view):
        # Never join unrelated captures. If a voxel is replaced, all patches
        # using its previous point must be withdrawn as well.
        fresh = [row for row in self.rows if row[6] == view.capture]
        added = evidence(view, fresh)
        self.patches.extend([fresh[i] for i in face] for face in added["patches"])
        self.groups.extend((obj["kind"], [fresh[i] for i in obj["indices"]])
                           for obj in added["objects"])
        index = {id(row): i for i, row in enumerate(self.rows)}
        self.patches = [p for p in self.patches if all(id(r) in index for r in p)][-4096:]
        self.groups = [(k, g) for k, g in self.groups if all(id(r) in index for r in g)][-12:]
        return dict(patches=[[index[id(r)] for r in p] for p in self.patches],
                    objects=[dict(kind=k, indices=[index[id(r)] for r in g]) for k, g in self.groups])

    def _identify(self, view, batch):
        """Only fresh, paired estimates can vote for a workspace or change it."""
        self.observations = (self.observations + [
            {"eye": view.eye.tolist(), "rows": batch}
        ])[-12:]
        if not self.library or self.conflicts:
            return None
        # Compare with the immutable start-of-task library. Observations saved
        # during this task cannot vote for their own recognition.
        result = recognize(self.candidates, self.observations)
        if not self.candidates:
            # First map for this scope. A small patch cannot name a workspace.
            spread = np.ptp(np.asarray([row[:3] for row in batch]), axis=0)
            if self.new_id or (len(batch) >= 8 and sum(spread >= 30) >= 2):
                result = dict(status="learning", environment=None, confidence=0.)
        if result["status"] in ("learning", "distinct"):
            self.new_id = self.new_id or secrets.token_hex(8)
            result["environment"] = self.new_id
        self.recognition = result
        return result["environment"]

    def _practice_stereo(self, sample, view, cancelled):
        """Color supported full-resolution matches. The simulator keeps sub-tick poses."""
        from sim.so101.planning.paired_depth import triangulate

        estimates = []
        for point in triangulate(self.practice_reference, sample, cancelled):
            uv = view.project(point)
            if uv is not None:
                x, y = (int(v) for v in uv[:2])
                estimates.append((point.tolist(), view.rgb[y, x].tolist()))
        return estimates

    def observe(self, sample, *, cancelled=lambda: False):
        if (sample.get("id") != ARM or self.physical == bool(sample.get("simulation")) or
                sample.get("state") != "Holding" or sample.get("busy") or any(sample.get("faults", []))):
            raise ValueError("Expected paired idle wrist observation for this arm")
        view = self.geometry.view(sample)
        precise = not self.physical and "measured_deg" in sample
        if precise:
            # A paired simulator pose must round to the same encoder readings.
            from sim.so101.twin.profile import TICKS
            angles = np.asarray(sample["measured_deg"], dtype=float)
            if (sample.get("motion_permitted") is not False or angles.shape != (6,)
                    or not np.allclose(angles, view.measured_deg, rtol=0, atol=180/TICKS+1e-5)):
                raise ValueError("Mismatched simulated camera pose")
        if self.last is not None and view.capture <= self.last.capture:
            if (view.capture == self.last.capture and np.array_equal(view.rgb, self.last.rgb)
                    and np.array_equal(view.measured_deg, self.last.measured_deg)):
                return self.summary
            raise ValueError("Unordered wrist exposure")

        before = self.rows
        prior = self.recognition.copy()
        if any(row[6] > view.capture for row in before):
            raise ValueError("Saved scene is ahead of the wrist clock")
        ref = self.reference
        shift = math.dist(view.eye, ref.eye) if ref is not None else 0
        estimates = []
        if ref is None or shift > 250 or view.capture - ref.capture > 12_000:
            self.reference = view
            shift = 0
        elif shift < .01:
            # Refresh stationary images before a long model decision ends.
            self.reference = view
        elif shift >= 12:
            if precise and self.practice_reference is not None:
                # Keep the wide reference for the short rehearsal. A new
                # matched pair is required for every fresh depth estimate.
                estimates = self._practice_stereo(sample, view, cancelled)
            else:
                estimates = triangulate_pair(ref, view)
            if estimates and not precise:
                self.reference = view
        if self.reference is view:
            self.practice_reference = sample.copy() if precise else None

        batch = [[*(round(v, 2) for v in xyz), *rgb, view.capture] for xyz, rgb in estimates]
        base = before
        chosen = self._identify(view, batch) if batch else None
        if chosen is not None:
            base = before if prior["environment"] == chosen else self.heads.get(chosen, (None, []))[1]
            if prior["environment"] != chosen:
                batch = [row for observation in self.observations for row in observation["rows"]]
        elif batch and (self.candidates or self.conflicts):
            # Never blend a partial view with an unrelated restored scene.
            base = []
            batch = [row for observation in self.observations for row in observation["rows"]]
        # Color agreement cannot confirm depth. Withdraw unsupported points
        # without treating a possible occlusion as evidence of empty space.
        kept, compatible = [], 0
        for row in base + batch:
            if row[6] > view.capture:
                raise ValueError("Inconsistent scene clock")
            state = "matched" if row[6] == view.capture else _appearance(view, row)
            if state == "disputed":
                self.disputed += 1
            else:
                kept.append(row)
                compatible += state == "compatible"
        self.rows = _merge(kept)
        previous_surface = self.surface
        try:
            self._display_surface(ref, view, chosen, bool(estimates))
        except (OSError, ValueError, ArithmeticError):
            # Display failures cannot modify the sparse planning evidence.
            self.surface = None
            self.surface_environment = None
        if chosen and (self.rows != self.heads.get(chosen, (None, []))[1]
                       or self.surface is not previous_surface):
            parent = self.heads.get(chosen, (None,))[0]
            version = self.library.save(chosen, self.rows, parent=parent,
                                        surface=self.surface if self.rows else None)
            self.heads[chosen] = version, self.rows
        if self.store and self.rows != before:
            self.store.save(self.rows)
        shared = None
        support = self._support(view)
        if self.publish and (self.last is None or self.rows != before or prior != self.recognition
                             or self.retry_publication):
            shared = self.publish(dict(device_id=ARM, frame=FRAME, capture_ms=view.capture,
                                       recognition=self.recognition, points=self.rows, **support)) is True
            self.retry_publication = not shared
        self.last = view
        representatives = self.rows[::max(1, math.ceil(len(self.rows)/12))]
        self.summary = {
            "frame": FRAME, "device_id": ARM, "capture_ms": view.capture,
            "recognition": self.recognition, "conflicting_versions": len(self.conflicts),
            "motion_permitted": False, "calibration": "nominal_unverified",
            "reference_ms": self.reference.capture, "camera_shift_mm": round(shift, 2),
            "matched_now": len(estimates), "point_count": len(self.rows),
            "provisional_patches": len(self.patches),
            "patch_sample": [dict(vertices_mm=[p[:3] for p in face], age_ms=view.capture-face[0][6])
                             for face in self.patches[-4:]],
            "possible_objects": [
                dict(appearance=k, center_mm=np.mean([r[:3] for r in g], axis=0).round(1).tolist(),
                     age_ms=view.capture-g[0][6], identity="unverified")
                for k, g in self.groups],
            "compatible_color_only": compatible, "withdrawn_as_changed_or_occluded": self.disputed,
            "unobserved_space": "unknown", "clearance": "unknown",
            "sample": [dict(xyz_mm=r[:3], rgb=r[3:6], age_ms=view.capture-r[6],
                            source="matched_pair" if r[6] == view.capture else "historical_estimate")
                       for r in representatives],
            "published": shared,
        }
        return self.summary


def main():
    """Manage private spatial memory without starting a task or a pilot."""
    import argparse
    from .astra import STATE, exclusive
    from . import environment_agent as agent

    parser = argparse.ArgumentParser(description=main.__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--clear-saved-map", action="store_true")
    action.add_argument("--sync-private", type=Path, metavar="CHECKOUT")
    action.add_argument("--enable-private", type=Path, metavar="CHECKOUT")
    action.add_argument("--create-map-key", action="store_true",
                        help="Create an owner-only key locally, without enabling sync")
    action.add_argument("--enable-encrypted", action="store_true",
                        help="Publish this workspace's encrypted history to public Northstar")
    action.add_argument("--disable-private", "--disable-sync", action="store_true")
    action.add_argument("--sync-status", action="store_true")
    args = parser.parse_args()
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args.sync_status:
        replica = agent.Replica.configured(STATE)
        from .encrypted_maps import EncryptedReplica
        mode = "Encrypted Northstar" if isinstance(replica, EncryptedReplica) else "Private sync"
        print("Local only" if not replica else
              f"{mode} · {'pending' if replica.pending() else 'current'} · "
              f"{len(replica.library.conflicts())} conflicting environments")
        return
    with exclusive(STATE):
        if args.create_map_key:
            from .encrypted_maps import create_key
            print(f"Keep this key private. Created {create_key(STATE)}")
            return
        if args.enable_encrypted:
            agent.install(STATE, encrypted=True)
            print("Encrypted map sync to Northstar enabled on this Mac.")
            return
        if args.enable_private:
            agent.install(STATE, args.enable_private)
            print("Automatic private sync enabled on this Mac.")
            return
        if args.disable_private:
            agent.disable(STATE)
            print("Automatic sync disabled. Local history retained.")
            return
        with agent.locked(STATE, wait=True):
            manage(STATE, args)


def manage(root, args):
    from .environment_agent import Replica
    from .environment_sync import sync

    replica = Replica.configured(root)
    if args.clear_saved_map:
        store = bench_store(root)
        store.clear()
        EnvironmentLibrary(root, store.identity).clear()
        if replica:
            replica.notify()
        print("Cleared the active workspace on this Mac. Old versions remain historical.")
    else:
        from .encrypted_maps import EncryptedReplica
        if isinstance(replica, EncryptedReplica):
            raise ValueError("Disable encrypted sync before changing destinations")
        library = EnvironmentLibrary(root, bench_store(root).identity)
        sync(library, args.sync_private, expected_origin=replica.origin if replica else None)
        print(f"Private sync complete. Conflicting environments: {len(library.conflicts())}.")


if __name__ == "__main__":
    main()
