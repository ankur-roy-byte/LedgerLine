"""Command handlers — one tiny class per command. No transaction management
(the command bus owns that), no HTTP, no serialization. Pure orchestration of
the domain against the unit of work.
"""
