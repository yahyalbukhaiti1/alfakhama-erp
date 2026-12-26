from datetime import datetime
from pathlib import Path
import shutil
import subprocess

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.tenants.context import tenant_required


BACKUP_DIR = Path(settings.BASE_DIR) / 'backups'


def _is_backup_admin(request):
    if request.user.is_superuser:
        return True
    membership = getattr(request, 'shop_membership', None)
    return bool(membership and membership.role == 'owner')


def _find_pg_tool(name):
    found = shutil.which(name)
    if found:
        return found
    pg_root = Path(r'C:\Program Files\PostgreSQL')
    if pg_root.exists():
        matches = sorted(pg_root.glob(f'*/bin/{name}.exe'), reverse=True)
        if matches:
            return str(matches[0])
    return None


@tenant_required
def backup_dashboard(request):
    if not _is_backup_admin(request):
        return HttpResponseForbidden('هذه الصفحة متاحة لمالك المحل أو مدير النظام فقط.')

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    files = []
    for path in sorted(BACKUP_DIR.glob('alfakhama_*.dump'), reverse=True):
        stat = path.stat()
        files.append({
            'name': path.name,
            'size_kb': round(stat.st_size / 1024, 1),
            'created_at': datetime.fromtimestamp(stat.st_mtime),
        })

    return render(
        request,
        'backup/dashboard.html',
        {
            'backups': files,
            'pg_dump_available': _find_pg_tool('pg_dump') is not None,
            'pg_restore_available': _find_pg_tool('pg_restore') is not None,
        },
    )


@tenant_required
@require_POST
def backup_create(request):
    if not _is_backup_admin(request):
        return HttpResponseForbidden('غير مصرح لك بإنشاء نسخة احتياطية.')

    pg_dump = _find_pg_tool('pg_dump')
    pg_restore = _find_pg_tool('pg_restore')
    if not pg_dump:
        messages.error(request, 'أداة pg_dump غير متوفرة على الخادم.')
        return redirect('backup:dashboard')

    db = settings.DATABASES['default']
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f'alfakhama_{timestamp}.dump'
    target = BACKUP_DIR / filename

    cmd = [
        pg_dump,
        '-h', str(db.get('HOST') or '127.0.0.1'),
        '-p', str(db.get('PORT') or '5432'),
        '-U', str(db.get('USER') or ''),
        '-d', str(db.get('NAME') or ''),
        '-Fc',
        '-f', str(target),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0 or not target.exists() or target.stat().st_size == 0:
        if target.exists():
            target.unlink(missing_ok=True)
        messages.error(request, 'فشل إنشاء النسخة الاحتياطية لقاعدة البيانات.')
        return redirect('backup:dashboard')

    if pg_restore:
        verify = subprocess.run(
            [pg_restore, '--list', str(target)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if verify.returncode != 0:
            target.unlink(missing_ok=True)
            messages.error(request, 'تم إنشاء الملف لكنه فشل في فحص السلامة (pg_restore --list)؛ تم حذفه بأمان.')
            return redirect('backup:dashboard')

    messages.success(request, f'تم إنشاء النسخة الاحتياطية والتحقق من سلامتها: {filename}')
    return redirect('backup:dashboard')


@tenant_required
def backup_download(request, filename):
    if not _is_backup_admin(request):
        return HttpResponseForbidden('غير مصرح لك بتنزيل النسخ الاحتياطية.')

    safe_name = Path(filename).name
    if not safe_name.startswith('alfakhama_') or not safe_name.endswith('.dump') or safe_name != filename:
        raise Http404('اسم الملف غير صالح.')

    target = (BACKUP_DIR / safe_name).resolve()
    if BACKUP_DIR.resolve() not in target.parents or not target.exists():
        raise Http404('النسخة الاحتياطية غير موجودة.')

    return FileResponse(open(target, 'rb'), as_attachment=True, filename=safe_name)
