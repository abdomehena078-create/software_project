"""Run the local Flask app: python app.py."""
import os
from src.controllers import app, start_deadline_worker
from src.models import database as m

if __name__ == '__main__':
    m.init_db(seed=os.environ.get('QUIZ_NO_DEMO')!='1')
    stop=start_deadline_worker()
    try:
        app.run(host=os.getenv('QUIZ_HOST','127.0.0.1'),port=int(os.getenv('QUIZ_PORT','8000')),debug=False,use_reloader=False)
    finally:
        stop.set()
