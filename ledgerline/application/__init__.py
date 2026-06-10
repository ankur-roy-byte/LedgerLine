"""Application layer — orchestration.

Depends only on the domain and on *ports* (Protocols). It never imports an
infrastructure adapter directly; the composition root injects concrete adapters
that satisfy the ports. This is the dependency-inversion boundary.
"""
