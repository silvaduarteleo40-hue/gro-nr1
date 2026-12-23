/**
 * Configuracao padrao do PWA (Modelo B - SaaS Multi-Tenant Supabase).
 * A URL e a Anon Key sao chaves publicas do cliente; a seguranca real
 * e garantida pelo Login (Supabase Auth) + Row Level Security (RLS).
 *
 * Podem ser definidas via variaveis de ambiente (VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY),
 * diretamente aqui no build, ou sobrepostas via QR Code gerado pelo PC (#sb_url=...&sb_key=...).
 */
export const DEFAULT_PWA_URL = "https://silvaduarteleo40-hue.github.io/gro-nr1/";
export const DEFAULT_CLOUD_URL = (
  import.meta.env.VITE_SUPABASE_URL || "https://thgbxyrpkajtcmrabluc.supabase.co"
).trim();
export const DEFAULT_ANON_KEY = (
  import.meta.env.VITE_SUPABASE_ANON_KEY || "sb_publishable_C4X5g-iUrKsBUPdsDkZt0g_V-0EzUlh"
).trim();
