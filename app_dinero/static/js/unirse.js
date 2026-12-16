/**
 * unirse.js - Gestión de búsqueda y redirección (Versión USDC)
 */

let provider;

document.addEventListener('DOMContentLoaded', async () => {
    const inputCodigo = document.getElementById('inputCodigo');
    const btnBuscar = document.getElementById('btnBuscarJunta');
    const btnConfirmar = document.getElementById('btnConfirmarUnirse');
    const preview = document.getElementById('previewJunta');
    const infoResumen = document.getElementById('infoResumen');

    // 1. Conectar Wallet para visualización en el header (Consistente con index.js)
    if (window.ethereum) {
        provider = new ethers.BrowserProvider(window.ethereum);
        try {
            const accounts = await window.ethereum.request({ method: 'eth_accounts' });
            if (accounts.length > 0) {
                const addr = accounts[0];
                const badge = document.getElementById('walletAddress');
                if (badge) {
                    badge.textContent = addr.slice(0, 6) + "..." + addr.slice(-4);
                    badge.classList.add('connected');
                }
            }
        } catch (e) {
            console.warn("Wallet no conectada.");
        }
    }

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
                
                // Formatear el aporte para que se vea como moneda (ej: 100.00)
                const aporteLimpio = parseFloat(j.cantidad_aporte).toFixed(2);
                
                // 3. Renderizado del Resumen con USDC
                infoResumen.innerHTML = `
                    <div class="resumen-item">
                        <p><strong>👑 Organizador:</strong> <code>${j.direccion_organizador.slice(0, 10)}...${j.direccion_organizador.slice(-4)}</code></p>
                        <p><strong>💵 Aporte Mensual:</strong> ${aporteLimpio} USDC</p>
                        <p><strong>👥 Participantes:</strong> ${j.participantes_actuales} / ${j.numero_participantes}</p>
                        <p><strong>📊 Estado:</strong> <span class="badge-status status-${j.estado.toLowerCase()}">${j.estado}</span></p>
                    </div>
                `;
                
                preview.style.display = 'block';
                
                // Configurar redirección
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