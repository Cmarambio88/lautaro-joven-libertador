"""Une index.html con el robot de pruebas en tests/prueba.html."""
from pathlib import Path
RAIZ = Path(__file__).resolve().parent.parent
pagina = (RAIZ / 'index.html').read_text(encoding='utf-8')
robot = (RAIZ / 'tests' / 'robot.js').read_text(encoding='utf-8')
corte = pagina.rindex('</body>')
(RAIZ / 'tests' / 'prueba.html').write_text(pagina[:corte] + '<script>\n' + robot + '</script>\n' + pagina[corte:], encoding='utf-8', newline='\n')
print('tests/prueba.html listo')