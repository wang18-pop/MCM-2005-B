"""Local toll plaza dashboard."""

def create_app(results_dir=None, config_path=None, demo_mode=False):
    from .app import create_app as factory

    return factory(results_dir, config_path, demo_mode)
