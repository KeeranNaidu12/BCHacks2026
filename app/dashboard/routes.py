from pathlib import Path
from flask import Blueprint, render_template, current_app

bp = Blueprint('dashboard', __name__)

@bp.get('/')
def home():
    return render_template('dashboard/home.html')

@bp.get('/preview/login')
def login():
    return render_template('auth/login.html')

@bp.get('/preview/signup')
def signup():
    return render_template('auth/signup.html')

@bp.get('/preview/join')
def join():
    return render_template('households/join.html')

@bp.get('/privacy')
def privacy():
    return render_template('privacy.html')

@bp.get('/preview/groups')
def groups():
    return render_template('groups/index.html')

@bp.get('/preview/groups/create')
def create_group():
    return render_template('groups/create.html')

@bp.get('/preview/households')
def households():
    return render_template('households/index.html')

@bp.get('/preview/dashboard')
def overview():
    vendor = Path(current_app.static_folder) / 'vendor'
    ready = all((vendor / name).is_file() for name in ('htmx.min.js','leaflet/leaflet.js','leaflet/leaflet.css'))
    return render_template('dashboard/overview.html', vendor_ready=ready)

@bp.get('/preview/dashboard/list')
def preview_list():
    return render_template('dashboard/list.html')
