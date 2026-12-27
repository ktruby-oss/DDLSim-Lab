"""Gradient averaging over ZeroMQ or MPI, as alternatives to Gloo.

Both offer ``rank``, ``world_size``, ``average(tensor)`` (in place) and ``close()``.
"""

import os


class ZmqTransport:
    """Star topology: rank 0 gathers every gradient, averages and sends it back."""

    def __init__(self, rank=None, world_size=None, address=None, port=None, timeout_s=180):
        import zmq
        self.rank = int(os.environ["RANK"] if rank is None else rank)
        self.world_size = int(os.environ["WORLD_SIZE"] if world_size is None else world_size)
        address = address or os.environ["MASTER_ADDR"]
        port = int(port or os.environ.get("MASTER_PORT", 29500))
        self.context = zmq.Context()
        self.socket = self.context.socket(zmq.ROUTER if self.rank == 0 else zmq.DEALER)
        for option in (zmq.RCVTIMEO, zmq.SNDTIMEO):
            self.socket.setsockopt(option, timeout_s * 1000)
        self.socket.setsockopt(zmq.LINGER, 5000)
        if self.rank == 0:
            self.socket.bind(f"tcp://{address}:{port}")
        else:
            self.socket.setsockopt(zmq.IDENTITY, str(self.rank).encode())
            self.socket.connect(f"tcp://{address}:{port}")

    def average(self, tensor):
        import torch
        if self.world_size == 1:
            return tensor
        values = tensor.numpy()
        if self.rank:
            self.socket.send(values.tobytes())
            tensor.copy_(torch.frombuffer(bytearray(self.socket.recv()), dtype=tensor.dtype))
            return tensor
        total, peers = tensor.clone(), []
        while len(peers) < self.world_size - 1:
            identity, payload = self.socket.recv_multipart()
            if identity in peers or len(payload) != values.nbytes:
                raise RuntimeError("unexpected ZeroMQ message")
            peers.append(identity)
            total += torch.frombuffer(bytearray(payload), dtype=tensor.dtype)
        tensor.copy_(total / self.world_size)
        result = tensor.numpy().tobytes()
        for identity in peers:
            self.socket.send_multipart([identity, result])
        return tensor

    def close(self):
        self.socket.close()
        self.context.term()


class MpiTransport:
    """MPI Allreduce through mpi4py. Start the ranks with mpiexec."""

    def __init__(self):
        from mpi4py import MPI  # pylint: disable=no-name-in-module  (compiled extension)
        self._mpi = MPI
        self.rank = MPI.COMM_WORLD.Get_rank()
        self.world_size = MPI.COMM_WORLD.Get_size()

    def average(self, tensor):
        self._mpi.COMM_WORLD.Allreduce(self._mpi.IN_PLACE, tensor.numpy(), op=self._mpi.SUM)
        tensor /= self.world_size
        return tensor

    def close(self):
        pass
