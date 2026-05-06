from flask import Flask, request, jsonify, send_file, make_response
import os
import json
from datetime import datetime
from pathlib import Path
import shutil

app = Flask(__name__)

# Базовая директория для хранения файлов
BASE_STORAGE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'storage')

# Создаем базовую директорию, если она не существует
os.makedirs(BASE_STORAGE_PATH, exist_ok=True)


def get_file_path(request_path):
    """Получает полный путь к файлу на основе URL пути"""
    # Убираем ведущий слэш и объединяем с базовой директорией
    clean_path = request_path.strip('/')
    if not clean_path:
        return BASE_STORAGE_PATH
    
    file_path = os.path.normpath(os.path.join(BASE_STORAGE_PATH, clean_path))
    
    # Проверка безопасности: путь должен быть внутри BASE_STORAGE_PATH
    if not file_path.startswith(BASE_STORAGE_PATH):
        return None
    
    return file_path


def get_file_info(file_path):
    """Получает информацию о файле"""
    stat = os.stat(file_path)
    return {
        'size': stat.st_size,
        'modified': datetime.fromtimestamp(stat.st_mtime).isoformat(),
        'created': datetime.fromtimestamp(stat.st_ctime).isoformat()
    }


def list_directory(dir_path):
    """Список файлов и директорий в указанной директории"""
    if not os.path.exists(dir_path) or not os.path.isdir(dir_path):
        return None
    
    items = []
    for item in os.listdir(dir_path):
        item_path = os.path.join(dir_path, item)
        item_info = {
            'name': item,
            'type': 'directory' if os.path.isdir(item_path) else 'file'
        }
        
        if os.path.isfile(item_path):
            stat = os.stat(item_path)
            item_info.update({
                'size': stat.st_size,
                'modified': datetime.fromtimestamp(stat.st_mtime).isoformat()
            })
        
        items.append(item_info)
    
    return sorted(items, key=lambda x: (x['type'] != 'directory', x['name'].lower()))


@app.route('/', defaults={'path': ''}, methods=['GET', 'PUT', 'HEAD', 'DELETE'])
@app.route('/<path:path>', methods=['GET', 'PUT', 'HEAD', 'DELETE'])
def storage_handler(path):
    """Основной обработчик для всех операций с файлами"""
    
    file_path = get_file_path(path)
    
    if file_path is None:
        return jsonify({'error': 'Invalid path'}), 400
    
    # HEAD метод - получение информации о файле
    if request.method == 'HEAD':
        if not os.path.exists(file_path):
            return '', 404
        
        if os.path.isdir(file_path):
            return '', 400  # HEAD для директорий
        
        try:
            info = get_file_info(file_path)
            response = make_response('', 200)
            response.headers['Content-Length'] = info['size']
            response.headers['Last-Modified'] = info['modified']
            response.headers['X-File-Size'] = info['size']
            response.headers['X-File-Modified'] = info['modified']
            return response
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    # GET метод - получение файла или списка файлов
    elif request.method == 'GET':
        if not os.path.exists(file_path):
            return jsonify({'error': 'File or directory not found'}), 404
        
        if os.path.isdir(file_path):
            # Возвращаем список файлов в директории
            items = list_directory(file_path)
            if items is None:
                return jsonify({'error': 'Cannot list directory'}), 500
            
            return jsonify({
                'path': '/' + path if path else '/',
                'type': 'directory',
                'items': items
            }), 200
        else:
            # Возвращаем файл
            try:
                return send_file(file_path)
            except Exception as e:
                return jsonify({'error': str(e)}), 500
    
    # PUT метод - загрузка/создание файла
    elif request.method == 'PUT':
        # Получаем родительскую директорию
        parent_dir = os.path.dirname(file_path)
        
        # Создаем директорию, если нужно (АВТОМАТИЧЕСКИ)
        os.makedirs(parent_dir, exist_ok=True)
        
        if os.path.isdir(file_path):
            return jsonify({'error': 'Cannot overwrite directory with file'}), 400
        
        try:
            # Получаем данные из запроса
            data = request.get_data()
            
            # Проверяем, существовал ли файл до этого
            file_existed = os.path.exists(file_path)
            
            # Записываем файл (перезаписываем если существует)
            with open(file_path, 'wb') as f:
                f.write(data)
            
            info = get_file_info(file_path)
            
            # Возвращаем 201 если файл создан, 200 если перезаписан
            status_code = 201 if not file_existed else 200
            
            return jsonify({
                'message': 'File uploaded successfully',
                'path': '/' + path,
                'size': info['size'],
                'modified': info['modified']
            }), status_code
            
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    # DELETE метод - удаление файла или директории
    elif request.method == 'DELETE':
        if not os.path.exists(file_path):
            return jsonify({'error': 'File or directory not found'}), 404
        
        try:
            if os.path.isdir(file_path):
                # Удаляем директорию рекурсивно
                shutil.rmtree(file_path)
                return jsonify({
                    'message': 'Directory deleted successfully',
                    'path': '/' + path
                }), 200
            else:
                # Удаляем файл
                os.remove(file_path)
                return jsonify({
                    'message': 'File deleted successfully',
                    'path': '/' + path
                }), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    return jsonify({'error': 'Method not allowed'}), 405


@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Not found'}), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify({'error': 'Method not allowed'}), 405


@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Internal server error'}), 500


if __name__ == '__main__':
    print("File Storage API started!")
    print(f"Storage directory: {BASE_STORAGE_PATH}")
    print("Available endpoints:")
    print("  GET    /<path>          - Get file or list directory")
    print("  PUT    /<path>          - Upload/create file")
    print("  HEAD   /<path>          - Get file info (headers only)")
    print("  DELETE /<path>          - Delete file or directory")
    print("\nServer running on http://localhost:5000")
    
    app.run(host='0.0.0.0', port=5000, debug=True)
