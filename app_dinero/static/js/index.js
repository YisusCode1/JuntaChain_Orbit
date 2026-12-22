// app_dinero/static/js/index.js - Versión Stellar Soroban (MetaMask + Stellar Snap)

document.addEventListener("DOMContentLoaded", async () => {
    const connectBtn = document.getElementById("connectWalletBtn");
    const walletBadge = document.getElementById("walletAddress");

    function formatAddress(addr) {
        if (!addr) return "";
        const upper = addr.trim().toUpperCase();
        return `${upper.slice(0, 6)}...${upper.slice(-4)}`;
    }

    function updateWalletUI(address) {
        if (!address) {
            if (connectBtn) {
                connectBtn.textContent = "Conectar Wallet";
                connectBtn.classList.remove("connected");
            }
            if (walletBadge) {
                walletBadge.textContent = "Wallet Desconectada";
                walletBadge.classList.remove("connected");
            }
            return;
        }

        const formatted = formatAddress(address);
        if (connectBtn) {
            connectBtn.textContent = formatted;
            connectBtn.classList.add("connected");
        }
        if (walletBadge) {
            walletBadge.textContent = formatted;
            walletBadge.classList.add("connected");
        }

        cargarHistorial(address);
    }

    async function cargarHistorial(address) {
        const container = document.getElementById("listaJuntas") || document.getElementById("historialJuntas");
        if (!container) return;

        try {
            const resp = await fetch(`/api/mi_historial/?wallet=${encodeURIComponent(address.toUpperCase())}`);
            const data = await resp.json();

            if (data.status !== "ok" || !data.juntas || data.juntas.length === 0) {
                container.innerHTML = `<p class="text-muted">Aún no participas en ninguna junta.</p>`;
                return;
            }

            container.innerHTML = data.juntas
                .map(
                    (j) => `
                <div class="junta-card">
                    <div class="junta-card-header">
                        <strong>Junta ${j.codigo}</strong>
                        <span class="badge-status status-${(j.estado || "").toLowerCase()}">${j.estado}</span>
                    </div>
                    <p>Aporte: ${j.monto_base} USDC · Turno: Mes ${j.mes_elegido}</p>
                    <a href="/junta/${j.codigo}/" class="btn btn-sm">Ver Junta</a>
                </div>
            `
                )
                .join("");
        } catch (err) {
            console.error("Error cargando historial:", err);
        }
    }

    // Conectar al hacer clic en el botón del header
    if (connectBtn) {
        connectBtn.addEventListener("click", async () => {
            if (!window.StellarWallet) {
                alert("No se detectó el adaptador Stellar Wallet.");
                return;
            }

            const current = window.StellarWallet.getAddress();
            if (current) {
                const desconectar = confirm(`Wallet conectada: ${current}\n\n¿Deseas desconectarla?`);
                if (desconectar) {
                    window.StellarWallet.disconnect();
                }
                return;
            }

            try {
                connectBtn.disabled = true;
                connectBtn.textContent = "Conectando...";
                const addr = await window.StellarWallet.connect();
                updateWalletUI(addr);
            } catch (err) {
                console.error("Error conectando wallet Stellar:", err);
                alert(err.message || "No se pudo conectar MetaMask (Stellar Snap).");
                updateWalletUI(null);
            } finally {
                connectBtn.disabled = false;
            }
        });
    }

    // Escuchar eventos globales de StellarWallet
    window.addEventListener("stellar:connected", (e) => {
        if (e.detail && e.detail.address) {
            updateWalletUI(e.detail.address);
        }
    });

    window.addEventListener("stellar:disconnected", () => {
        updateWalletUI(null);
    });

    // Restaurar sesión si ya estaba conectada
    if (window.StellarWallet) {
        const saved = window.StellarWallet.getAddress();
        if (saved) {
            updateWalletUI(saved);
        }
    }
});
