from flask import Flask, request, jsonify, abort, send_from_directory
from flask_sqlalchemy import SQLAlchemy
import requests
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import os
from pyngrok import conf, ngrok
import webbrowser
import threading

app = Flask(__name__, static_folder='../frontend')
CORS(app, resources={r"/api/": {"origins": "*"}, r"/login": {"origins": "*"}})

FRONTEND_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'frontend')

# Configuración Base de Datos y Modelos
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# -------------------------
# MODELOS
# -------------------------
class Vino(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    precio = db.Column(db.Float, nullable=False)
    stock = db.Column(db.Integer, nullable=False)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

# -------------------------
# INICIALIZACIÓN BD
# -------------------------
with app.app_context():
    db.create_all()
    
    if not User.query.first():
        admin = User(name='admin')
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
    
    if not Vino.query.first():
        vinos_demo = [
            Vino(nombre="Cabernet Sauvignon", precio=500, stock=10),
            Vino(nombre="Malbec Reserva", precio=450, stock=15),
            Vino(nombre="Merlot", precio=400, stock=20),
            Vino(nombre="Chardonnay", precio=350, stock=25),
        ]
        db.session.add_all(vinos_demo)
        db.session.commit()

# ---------------------------------------------------
# punto 1: API CRUD para Vinos
# ---------------------------------------------------
@app.route('/api/vinos', methods=['GET'])
def obtener_vinos():
    validar_usuario(request)
    vinos = Vino.query.all()
    return jsonify([{
        "id": v.id,
        "nombre": v.nombre,
        "precio": v.precio,
        "stock": v.stock
    } for v in vinos])

@app.route('/api/vinos', methods=['POST'])
def crear_vino():
    validar_usuario(request)
    data = request.get_json()
    
    if not data or not all(k in data for k in ("nombre", "precio", "stock")):
        return jsonify({"error": "Datos incompletos"}), 400
    
    nuevo = Vino(
        nombre=data['nombre'],
        precio=data['precio'],
        stock=data['stock']
    )
    db.session.add(nuevo)
    db.session.commit()
    return jsonify({"message": "Vino creado", "id": nuevo.id}), 201

@app.route('/api/vinos/<int:vino_id>', methods=['PUT'])
def actualizar_vino(vino_id):
    validar_usuario(request)
    vino = Vino.query.get(vino_id)
    if not vino:
        return jsonify({"error": "Vino no encontrado"}), 404
    
    data = request.get_json()
    vino.nombre = data.get('nombre', vino.nombre)
    vino.precio = data.get('precio', vino.precio)
    vino.stock = data.get('stock', vino.stock)
    db.session.commit()
    return jsonify({"message": "Vino actualizado"})

@app.route('/api/vinos/<int:vino_id>', methods=['DELETE'])
def eliminar_vino(vino_id):
    validar_usuario(request)
    vino = Vino.query.get(vino_id)
    if not vino:
        return jsonify({"error": "Vino no encontrado"}), 404
    db.session.delete(vino)
    db.session.commit()
    return jsonify({"message": "Vino eliminado"})

# ---------------------------------------------------
# punto 2: API para Gestión de Usuarios
# ---------------------------------------------------
@app.route('/api/registro', methods=['POST'])
def registro():
    data = request.get_json()
    if not data or not data.get('name') or not data.get('password'):
        return jsonify({"error": "Nombre y contraseña requeridos"}), 400

    if User.query.filter_by(name=data['name']).first():
        return jsonify({"error": "El usuario ya existe"}), 409

    nuevo_usuario = User(name=data['name'])
    nuevo_usuario.set_password(data['password'])
    db.session.add(nuevo_usuario)
    db.session.commit()

    return jsonify({"message": "Usuario registrado", "id": nuevo_usuario.id}), 201

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    if not data or not data.get('name') or not data.get('password'):
        return jsonify({"error": "Nombre y contraseña requeridos"}), 400

    usuario = User.query.filter_by(name=data['name']).first()
    if not usuario or not usuario.check_password(data['password']):
        return jsonify({"error": "Credenciales inválidas"}), 401

    return jsonify({"message": "Login exitoso", "id": usuario.id, "name": usuario.name}), 200

# --------------------------------------------------
# punto 3: Middleware de Autenticación
# --------------------------------------------------
def validar_usuario(request):
    """Valida que el usuario esté autenticado"""
    if request.method == 'OPTIONS':
        return
    
    auth_header = request.headers.get('Authorization')
    if auth_header:
        try:
            user_id = auth_header.split()[1]  # Formato: Bearer <user_id>
            if User.query.get(user_id):
                return
        except:
            pass
    
    user_id = request.headers.get('user_id')
    if user_id and User.query.get(user_id):
        return
    
    abort(401, description="Usuario no autorizado")

# ---------------------------------------------------
# punto extra: API externa (ejemplo vinos desde API pública fake)
# ---------------------------------------------------
@app.route('/api/external-wine', methods=['GET'])
def vino_externo():
    try:
        validar_usuario(request)
        url = "https://api.sampleapis.com/wines/reds"
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        return jsonify(data[:3])  # solo mostramos 3 vinos
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ---------------------------------------------------
# Conexión con Frontend
# ---------------------------------------------------
@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route('/<path:path>')
def static_files(path):
    return send_from_directory(app.static_folder, path)

if __name__ == '__main__':
    # Usa ngrok si lo necesitas
    conf.get_default().auth_token = '2zcUcyUHFysieaFoPkaKmtXTWkw_7dqkqEBpkDNL4ocAGev9R'
    public_url = ngrok.connect(5000)
    print(" * Ngrok URL:", public_url)

    webbrowser.open(str(public_url))
    threading.Thread(target=app.run, kwargs={"port": 5000}).start()
