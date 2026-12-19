"""Application factory and executable entry point for the quiz platform."""
import os
from flask import Flask
from config import CONFIGS, development_secret
from controllers import BLUEPRINTS
from controllers.helpers import register_filters
from controllers.middleware import register_middleware
from controllers.exam_controller import start_deadline_worker
import models as m


def create_app(config_name='development', config_overrides=None):
    """Build an isolated Flask app using development, testing, or production settings."""
    try:
        config_class = CONFIGS[config_name.lower()]
    except (AttributeError, KeyError) as exc:
        choices = ', '.join(sorted(CONFIGS))
        raise ValueError(f'Unknown configuration {config_name!r}; choose {choices}.') from exc

    app = Flask(
        __name__,
        template_folder=config_class.TEMPLATE_FOLDER,
        static_folder=config_class.STATIC_FOLDER,
    )
    app.config.from_object(config_class)
    if config_name.lower() == 'development' and not app.config.get('SECRET_KEY'):
        app.config['SECRET_KEY'] = development_secret()
    if os.environ.get('QUIZ_COOKIE_SECURE') == '1':
        app.config['SESSION_COOKIE_SECURE'] = True
    if config_overrides:
        app.config.update(config_overrides)
    if config_name.lower() == 'production' and not app.config.get('SECRET_KEY'):
        raise ValueError('Set QUIZ_SESSION_SECRET before creating a production app.')

    register_filters(app)
    register_middleware(app)
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)
    return app


app = create_app(os.environ.get('QUIZ_CONFIG', 'development'))

if __name__ == '__main__':
    m.init_db(seed=os.environ.get('QUIZ_NO_DEMO')!='1')
    stop=start_deadline_worker()
    try:
        app.run(host=os.getenv('QUIZ_HOST','127.0.0.1'),port=int(os.getenv('QUIZ_PORT','8000')),debug=False,use_reloader=False)
    finally:
        stop.set()
