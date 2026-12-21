# FGS GRO NR-1 — Coletor Enxuto Android (PWA + APK Capacitor)

Aplicativo leve e **offline-first** para vistorias NR-1 em campo, projetado para
nao lotar a memoria do celular:

- Baixa do PC ou do Supabase **somente** o checklist ativo e as visitas abertas;
- Comprime fotos da camera automaticamente para `1280px` (~200 KB) com calculo `SHA-256`;
- Coleta assinatura dupla (vistoriador + cliente) direto na tela touch;
- Sincroniza automaticamente assim que detectar sinal **4G/Wi-Fi** (Opcao C — Supabase)
  ou direto no escritorio via **Wi-Fi Local + PIN** (Opcao A — `.exe`);
- Apaga automaticamente do celular as midias ja confirmadas por `SHA-256`.

## Como testar agora no navegador / celular (PWA)
```bash
cd mobile_apk
npm install
npm run dev
```
Abra o endereco exibido no celular conectado no mesmo Wi-Fi (no Android Chrome,
toque em **Adicionar a tela inicial** para instalar como app).

## Como gerar o arquivo `.apk`
- **Sem instalar Android Studio no notebook (recomendado):** suba o projeto em um
  repositorio privado no GitHub e execute a Action `Build Android APK (FGS GRO NR-1)`
  (`.github/workflows/build-android-apk.yml`) para baixar o `.apk` pronto.
- **Em PC com Android Studio + Java 17:**
  ```bash
  npm install
  npm run build
  npx cap add android
  npx cap sync android
  cd android && ./gradlew assembleDebug
  ```
