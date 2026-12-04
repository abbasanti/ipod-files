# Explorador de iPod

Explorador de archivos de solo lectura para un iPod touch con jailbreak, por SFTP. Licencia MIT.

## Preparación
1. En el iPod, instalá **OpenSSH** desde Cydia o Sileo. Por USB no hace falta wifi.
2. En la PC, instalá Python 3 desde python.org y ejecutá `py -m pip install paramiko pymobiledevice3`.
   Para USB, la PC también necesita el controlador de Apple (viene con iTunes o Apple Dispositivos).
3. Ejecutá `py explorador_ipod.py`.

Por cable: conectá el iPod, desbloquealo y dejá marcada la casilla **USB** (la IP se ignora).
Por wifi: desmarcala e ingresá la IP del iPod (Ajustes > Wi-Fi). En ambos casos completá el usuario (`root` o `mobile`) y la contraseña.
La inicial suele ser `alpine`: cambiala con `passwd`.

## Uso
Doble clic abre carpetas. Seleccioná archivos o carpetas y tocá **Copiar a la PC**.
No borra ni modifica nada en el iPod y no sobrescribe archivos en la PC.
Los enlaces simbólicos dentro de una carpeta copiada se omiten.

Si avisa que la clave del equipo cambió (por ejemplo, tras restaurar el iPod o si otro
equipo tomó esa IP), verificalo y borrá `.explorador_ipod_hosts` de tu carpeta de usuario.
