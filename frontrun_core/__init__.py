"""frontrun_core -- the load-bearing engine modules for Frontrun.

These were promoted out of ``prototypes/diffusion-gap/`` into a real package so
the pipeline can import them cleanly instead of via sys.path hacks. Each module
is also runnable as a standalone script (the pipeline shells out to some):

    from frontrun_core import diffusion_gap, polarity_guard, embeddings_recall
    from frontrun_core import keys

    python3 frontrun_core/diffusion_gap.py <run-dir>
    python3 frontrun_core/polarity_guard.py <run-dir>
    python3 frontrun_core/embeddings_recall.py <run-dir>

``keys`` is the single source of API-credential discovery (public .env first).
"""
