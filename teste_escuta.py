from escuta import esperar_duas_palmas, gravar_ate_silencio, FS

while True:
    print("\n1) Bata duas palmas (Ctrl+C para sair)...")
    ruido = esperar_duas_palmas(debug=True)
    print(">>> DUAS PALMAS detectadas!")
    print("2) Fale uma frase e fique em silêncio...")
    audio = gravar_ate_silencio(ruido)
    print("Ninguém falou." if audio is None else f"Gravei {len(audio)/FS:.1f} segundos.")