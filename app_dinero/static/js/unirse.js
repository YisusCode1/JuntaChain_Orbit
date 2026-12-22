/**
 * unirse.js - Gestión de búsqueda y redirección (Versión USDC - Stellar Soroban)
 */

function renderWalletBadge(address) {
    if (!address) return;
    const badge = document.getElementById('walletAddress');
    if (badge) {
        const upper = address.trim().toUpperCase();
        badge.textContent = `${upper.slice(0, 6)}...${upper.slice(-4)}`;
        badge.classList.add('connected');
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const inputCodigo = document.getElementById('inputCodigo');
    const btnBuscar = document.getElementById('btnBuscarJunta');
    const btnConfirmar = document.getElementById('btnConfirmarUnirse');
    const preview = document.getElementById('previewJunta');
    const infoResumen = document.getElementById('infoResumen');

    // 1. Mostrar Wallet Stellar conectada (MetaMask + Stellar Snap)
    if (window.StellarWallet) {
        const addr = window.StellarWallet.getAddress();
        if (addr) renderWalletBadge(addr);
    }

    window.addEventListener('stellar:connected', (e) => {
        if (e.detail && e.detail.address) {
            renderWalletBadge(e.detail.address);
        }
    });

    // 2. Lógica de Búsqueda
    btnBuscar.onclick = async () => {
        const codigo = inputCodigo.value.trim().toUpperCase();

        if (codigo.length !== 6) {
            alert("El código debe tener exactamente 6 caracteres.");
            return;
        }

        btnBuscar.disabled = true;
        btnBuscar.textContent = "Buscando...";
        preview.style.display = 'none';

        try {
            const response = await fetch(`/api/buscar_junta/${codigo}/`);
            if (!response.ok) {
                throw new Error("Junta no encontrada");
            }

            const data = await response.json();

            if (data.status === 'ok') {
                const j = data.junta;
                const aporteLimpio = parseFloat(j.cantidad_aporte).toFixed(2);
                const orgAddr = (j.direccion_organizador || "").toUpperCase();

                infoResumen.innerHTML = `
                    <div class="resumen-item">
                        <p><strong>👑 Organizador:</strong> <code>${orgAddr.slice(0, 6)}...${orgAddr.slice(-4)}</code></p>
                        <p><strong>💵 Aporte Mensual:</strong> ${aporteLimpio} USDC</p>
                        <p><strong>👥 Participantes:</strong> ${j.participantes_actuales} / ${j.numero_participantes}</p>
                        <p><strong>📊 Estado:</strong> <span class="badge-status status-${j.estado.toLowerCase()}">${j.estado}</span></p>
                    </div>
                `;

                preview.style.display = 'block';
                btnConfirmar.onclick = () => {
                    window.location.href = `/junta/${j.codigo}/`;
                };
            }
        } catch (err) {
            console.error("Error en búsqueda:", err);
            alert("❌ No se encontró la junta. Revisa que el código sea correcto.");
        } finally {
            btnBuscar.disabled = false;
            btnBuscar.textContent = "Buscar Junta";
        }
    };

    inputCodigo.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') btnBuscar.click();
    });
});
