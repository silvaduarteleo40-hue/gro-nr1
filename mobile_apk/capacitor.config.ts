import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "br.com.fgsengenharia.gronr1",
  appName: "FGS GRO NR-1",
  webDir: "dist",
  server: {
    // Permite comunicacao HTTP apenas para sincronizacao na rede Wi-Fi local (Opcao A)
    androidScheme: "https",
    cleartext: true,
  },
};

export default config;
