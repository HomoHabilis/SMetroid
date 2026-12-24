"""The movement network: PyTorch side for training, and playing through the C++ side in engine/policy.h."""
import ctypes as C

import numpy as np

from .game import ACTS, DEFAULT_ACTS, GOAL, Game, Params

QUANT, VH, VW, VC, VN, NA, CROP, H1, H2, HF = 4, 21, 25, 21, 128, 217, 9, 32, 64, 256
FRESH = 256  # longest episode kept in the buffers by default, in decisions


class Record(C.Structure):
    _fields_ = [(k, C.c_void_p) for k in ("bits", "dist", "vec", "act", "here", "value", "logp", "xy", "buttons")]


class Player(Game):
    """A game that the network, the hand-written macros or a list of buttons can play towards a goal."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        l = self.lib
        l.policy_set.argtypes = [C.c_void_p]
        l.policy_goal.argtypes = [C.c_void_p, C.c_void_p, C.c_int]
        l.policy_play.argtypes = [C.c_int, C.c_int, C.c_float, C.c_uint64, C.c_void_p, C.c_void_p, C.c_void_p]
        l.search_branches.argtypes = [C.c_int, C.c_int, C.c_int, C.c_uint64, C.c_void_p, C.c_void_p, C.c_void_p]
        l.policy_forward.argtypes = [C.c_void_p] * 5
        sizes = (C.c_int32 * 16)()
        n = l.policy_sizes(sizes)
        assert tuple(sizes[:10]) == (QUANT, VH, VW, VC, VN, NA, CROP, H1, H2, HF), "engine and policy.py disagree"
        self.n_weights = sizes[n - 1]
        self.share = 0.0  # how often the network picks the move in ordinary searches

    def run_search(self, goal, *a, **kw):
        """The network helps on the way to doors and places. Fights, locks, given ways and grappling stay with the hand-written moves."""
        special = any(kw.get(k) for k in ("fight", "kill", "stage", "push")) or len(kw.get("way", ())) or kw.get("lock_arg", -1) >= 0 or kw.get("weapons", 0) & 16
        if self.share and goal in ("door", "region") and not special:
            kw.setdefault("policy", self.share)
        return super().run_search(goal, *a, **kw)

    def set_net(self, weights):
        w = np.ascontiguousarray(weights, np.float32)
        if w.size != self.n_weights:
            w = np.ascontiguousarray(widen(w))
        assert w.size == self.n_weights
        self.lib.policy_set(w.ctypes.data)

    def aim(self, goal, arg=0, targets=(), rect=(0, 0, 0, 0), weapons=1, lock_arg=-1):
        """Give the order; the present state is where it starts."""
        p = Params()
        p.goal, p.goal_arg, p.quant, p.weapon_mask, p.lock_arg = GOAL[goal], arg, QUANT, weapons, lock_arg
        p.rect[:] = rect
        p.act[:] = [DEFAULT_ACTS[k] for k in ACTS]
        t = np.asarray(targets, np.int32)
        self.lib.policy_goal(C.byref(p), t.ctypes.data, t.size)

    def perform(self, mode, limit=FRESH, temp=1.0, seed=1, given=None, full=True):
        """Play from here. mode: "net", "macros" or "given". Returns a dict; won is 1, 0 (time up) or -1 (died, wrong door)."""
        if given is not None:
            given = np.ascontiguousarray(given, np.uint16)
            limit = len(given)
        out = dict(act=np.zeros(limit, np.int16), here=np.zeros(limit, np.float32), value=np.zeros(limit, np.float32),
                   logp=np.zeros(limit, np.float32), xy=np.zeros((limit, 2), np.int32), buttons=np.zeros(limit, np.uint16))
        if full:
            out.update(bits=np.zeros((limit, VH * VW), np.uint32), dist=np.zeros((limit, VH * VW), np.int8), vec=np.zeros((limit, VN), np.float32))
        rec = Record(**{k: v.ctypes.data for k, v in out.items()})
        won = C.c_int()
        n = self.lib.policy_play(dict(net=0, macros=1, given=2)[mode], limit, temp, seed, given.ctypes.data if given is not None else None,
                                 C.byref(rec), C.byref(won))
        self.emulated += n * QUANT
        out = {k: v[:n] for k, v in out.items()}
        return dict(out, won=won.value, n=n)

    def branches(self, k, shortest=8, longest=150, seed=1):
        """Up to k (buttons per decision, (x, y) reached) from the tree of the last search."""
        out, lens, ends = np.zeros((k, longest), np.uint16), np.zeros(k, np.int32), np.zeros((k, 2), np.int32)
        n = self.lib.search_branches(k, shortest, longest, seed, out.ctypes.data, lens.ctypes.data, ends.ctypes.data)
        return [(out[i, :lens[i]].copy(), tuple(ends[i].tolist())) for i in range(n)]

    def forward(self, bits, dist, vec):
        lg, v = np.zeros(NA, np.float32), np.zeros(1, np.float32)
        self.lib.policy_forward(bits.ctypes.data, dist.ctypes.data, vec.ctypes.data, lg.ctypes.data, v.ctypes.data)
        return lg, v[0]


def widen(w):
    """Weights of a network from before weapon selection (17 channels, 216 actions) for the present one: it never presses select."""
    w, vc, na, at, out = np.asarray(w, np.float32), 17, 216, 0, []
    c2h, c2w = ((VH - 1) // 2 - 1) // 2, ((VW - 1) // 2 - 1) // 2

    def take(*shape):
        nonlocal at
        n = int(np.prod(shape))
        at += n
        return w[at - n:at].reshape(shape)

    def channels(a, axis):  # the distance channel stays last
        body, last = np.split(a, [vc - 1], axis)
        shape = list(a.shape)
        shape[axis] = VC - vc
        return np.concatenate([body, np.zeros(shape, np.float32), last], axis)

    out += [channels(take(3, 3, vc, H1), 2), take(H1), take(3, 3, H1, H2), take(H2)]
    f = take(c2h * c2w * H2 + CROP * CROP * vc + VN, HF)
    a, b, c = np.split(f, [c2h * c2w * H2, c2h * c2w * H2 + CROP * CROP * vc])
    out += [a, channels(b.reshape(CROP * CROP, vc, HF), 1), c, take(HF), take(HF, HF), take(HF)]
    o, g = take(HF, na + 1), take(na + 1)
    out += [np.insert(o, na, 0, 1), np.insert(g, na, -30)]
    assert at == w.size
    return np.concatenate([p.ravel() for p in out])


def make_net():
    import torch
    from torch import nn

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.c1, self.c2 = nn.Conv2d(VC, H1, 3, 2), nn.Conv2d(H1, H2, 3, 2)
            c2h, c2w = ((VH - 1) // 2 - 1) // 2, ((VW - 1) // 2 - 1) // 2
            self.f1, self.f2 = nn.Linear(c2h * c2w * H2 + CROP * CROP * VC + VN, HF), nn.Linear(HF, HF)
            self.o = nn.Linear(HF, NA + 1)
            self.register_buffer("shift", torch.arange(VC - 1).view(1, VC - 1, 1, 1))
            with torch.no_grad():
                self.o.weight *= 0.1

        def tiles(self, bits, dist):
            b = (bits.view(-1, 1, VH, VW).int() >> self.shift & 1).float()
            return torch.cat([b, dist.view(-1, 1, VH, VW).float() / 32], 1)

        def forward(self, bits, dist, vec):
            x = self.tiles(bits, dist)
            y0, x0 = (VH - CROP) // 2, (VW - CROP) // 2
            crop = x[:, :, y0:y0 + CROP, x0:x0 + CROP].permute(0, 2, 3, 1).flatten(1)
            h = torch.relu(self.c2(torch.relu(self.c1(x)))).permute(0, 2, 3, 1).flatten(1)
            h = torch.relu(self.f2(torch.relu(self.f1(torch.cat([h, crop, vec], 1)))))
            o = self.o(h)
            return o[:, :NA], o[:, NA]

        def export(self):
            """All weights in the order engine/policy.h reads them."""
            parts = []
            for c in (self.c1, self.c2):
                parts += [c.weight.permute(2, 3, 1, 0), c.bias]
            for f in (self.f1, self.f2, self.o):
                parts += [f.weight.t(), f.bias]
            return torch.cat([p.detach().reshape(-1) for p in parts]).numpy().astype(np.float32)

    return Net()
