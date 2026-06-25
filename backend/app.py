import os
from bottle import Bottle, static_file

app = Bottle()
DIST = os.path.join(os.path.dirname(__file__), '..', 'frontend', 'dist')

@app.route('/')
def index():
    return static_file('index.html', root=DIST)

@app.route('/static/<filepath:path>')
def serve_static(filepath):
    return static_file(filepath, root=DIST)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)