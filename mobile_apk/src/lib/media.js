/**
 * Utilitarios de midia leve para campo:
 * - Compressao automatica da camera para max 1280px JPEG (qualidade 0.80 ~ 150-280 KB)
 * - Calculo de hash SHA-256 via Web Crypto API (para confirmar integridade antes de apagar no celular)
 */

export function newUuid() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export function nowUtcIso() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
}

export function nowLocalBr() {
  return new Date().toLocaleString("pt-BR");
}

export async function sha256HexFromBlob(blob) {
  const buffer = await blob.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", buffer);
  const bytes = new Uint8Array(digest);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * Redimensiona e comprime uma foto capturada pela camera no celular
 * para manter o armazenamento do APK sempre enxuto.
 */
export async function compressCameraPhoto(file, maxSide = 1280, quality = 0.8) {
  const bitmap = await createImageBitmap(file);
  const ratio = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const width = Math.max(1, Math.round(bitmap.width * ratio));
  const height = Math.max(1, Math.round(bitmap.height * ratio));

  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();

  const blob = await new Promise((resolve, reject) => {
    canvas.toBlob(
      (b) => (b ? resolve(b) : reject(new Error("Falha ao comprimir imagem."))),
      "image/jpeg",
      quality
    );
  });

  const sha256 = await sha256HexFromBlob(blob);
  return {
    blob,
    sha256,
    size: blob.size,
    width,
    height,
  };
}

export function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return "0 KB";
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
