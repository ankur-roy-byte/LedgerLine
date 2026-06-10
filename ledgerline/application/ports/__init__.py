"""Ports — abstract interfaces (typing.Protocol) the application depends on.

Infrastructure provides adapters that structurally satisfy these protocols.
Tests provide in-memory fakes. Neither the application nor the domain ever
imports a concrete adapter.
"""
