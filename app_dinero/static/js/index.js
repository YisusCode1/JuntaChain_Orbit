/**
 * index.js - Versión V3.1 (Email + MetaMask Unified Auth)
 * Maneja balances en Base Sepolia y el historial de juntas.
 * Usa juntaAuth (privy-auth.js) para conexión de cuenta.
 */

document.addEventListener("DOMContentLoaded", async () => {
    const connectWalletBtn = document.getElementById("connectWalletBtn");
    const crearJuntaBtn = document.getElementById("crear-junta-btn");
    const walletInfo = document.getElementById("walletInfo");
    const walletAddressSpan = document.getElementById("walletAddress");
    const walletBalanceSpan = document.getElementById("walletBalance");
    const walletEthSpan = document.getElementById("walletEthBalance");
    const walletCollateralSpan = document.getElementById("walletCollateral");
    const menu = document.getElementById("menu");
    const contenedorJuntas = document.getElementById("listaDevoluciones");

    const USDC_ADDR = "0x036CbD53842c5426634e7929541eC2318f3dCF7e";
    const ADMINPOOL_ADDR = "0x2d1e9D7BF93262E5176A5c2D175f97D520939bf8";
    const ABI_ERC20_MIN = ["function balanceOf(address owner) view returns (uint256)"];
    const ABI_ADMINPOOL_MIN = ["function colateralOf(uint256 juntaId, address wallet) view returns (uint256)"];

    // ======================================================
    // FUNCIÓN: Leer colateral real desde blockchain
    // ======================================================
    async function getColateralTotal(address, juntas) {
        try {
            const provider = juntaAuth.getProvider() || new ethers.JsonRpcProvider("https://sepolia.base.org");
            const contract = new ethers.Contract(ADMINPOOL_ADDR, ABI_ADMINPOOL_MIN, provider);

            let totalColateral = 0;

            for (const item of juntas) {
                if (item.estado !== "FINALIZADA" && item.estado !== "TERMINADA" && item.junta_id) {
                    try {
                        const colateral = await contract.colateralOf(
                            BigInt(item.junta_id),
                            address
                        );
                        totalColateral += parseFloat(ethers.formatUnits(colateral, 6));
                    } catch (e) {
                        console.warn(`Error leyendo colateral de junta ${item.junta_id}:`, e.message);
                    }
                }
            }

            return totalColateral;
        } catch (e) {
            console.error("Error leyendo colateral total:", e);
            return 0;
        }
    }

    // ======================================================
    // FUNCIÓN: Cargar Historial y Devoluciones (Backend)
    // ======================================================
    async function cargarHistorialYDevoluciones(address) {
        if (!contenedorJuntas) return;

        try {
            const response = await fetch(`/api/mi_historial/?wallet=${address.toLowerCase()}`);
            if (!response.ok) throw new Error("Error en respuesta del servidor");

            const data = await response.json();

            if (data.status === "ok" && data.juntas && data.juntas.length > 0) {
                let html = '<div class="historial-list">';

                data.juntas.forEach(item => {
                    const esFinalizada = item.estado === "FINALIZADA" || item.estado === "TERMINADA";
                    const montoBase = parseFloat(item.monto_base || 0);
                    const montoReal = parseFloat(item.monto_real || 0);
                    const montoDisplay = esFinalizada && montoReal > 0 ? montoReal : montoBase;

                    const statusClass = esFinalizada ? "status-ok" : "status-pending";
                    const statusText = esFinalizada ? "Liquidada ✅" : "En curso ⏳";

                    let etiquetaTipo = "Garantía en Contrato";
                    if (esFinalizada) {
                        etiquetaTipo = item.es_ganador ? "Premio Recibido 🏆" : "Garantía Devuelta 🔄";
                    }

                    html += `
                        <div class="historial-item">
                            <div class="historial-info">
                                <strong>Cod: ${item.codigo}</strong>
                                <small class="tipo-badge">${etiquetaTipo}</small>
                                <span>Mes elegido: ${item.mes_elegido}</span>
                            </div>
                            <div class="historial-meta">
                                <span class="monto-valor">${montoDisplay.toFixed(2)} USDC</span>
                                <span class="${statusClass}">${statusText}</span>
                            </div>
                        </div>`;
                });

                html += '</div>';
                contenedorJuntas.innerHTML = html;

                if (walletCollateralSpan) {
                    walletCollateralSpan.textContent = "...";
                    const colateralReal = await getColateralTotal(address, data.juntas);
                    walletCollateralSpan.textContent = colateralReal.toFixed(2);
                }

            } else {
                contenedorJuntas.innerHTML = "<p class='empty-text'>No tienes participaciones activas aún.</p>";
                if (walletCollateralSpan) walletCollateralSpan.textContent = "0.00";
            }
        } catch (err) {
            console.error("Error en historial:", err);
            contenedorJuntas.innerHTML = "<p class='error-text'>Error al sincronizar historial.</p>";
        }
    }

    // ======================================================
    // FUNCIÓN: Obtener Balances (Blockchain)
    // ======================================================
    async function getBalances(address) {
        try {
            const provider = juntaAuth.getProvider() || new ethers.JsonRpcProvider("https://sepolia.base.org");
            const network = await provider.getNetwork();
            console.log("Red detectada:", network.chainId.toString());

            const contract = new ethers.Contract(USDC_ADDR, ABI_ERC20_MIN, provider);

            const [usdcBigInt, ethBigInt] = await Promise.all([
                contract.balanceOf(address),
                provider.getBalance(address)
            ]);

            return {
                usdc: ethers.formatUnits(usdcBigInt, 6),
                eth: ethers.formatEther(ethBigInt)
            };
        } catch (e) {
            console.error("Error de conexión:", e.message);
            return { usdc: "0.00", eth: "0.0000" };
        }
    }

    // ======================================================
    // FUNCIÓN: Actualizar UI
    // ======================================================
    async function updateWalletUI(account) {
        if (!account) {
            if (walletInfo) walletInfo.style.display = "none";
            if (menu) menu.style.display = "none";
            if (crearJuntaBtn) crearJuntaBtn.disabled = true;
            if (connectWalletBtn) connectWalletBtn.textContent = "Iniciar Sesión";
            return;
        }

        if (walletInfo) walletInfo.style.display = "block";
        if (menu) menu.style.display = "block";
        if (crearJuntaBtn) crearJuntaBtn.disabled = false;

        // Mostrar email truncado (email auth) o label MetaMask
        const method = juntaAuth.getMethod();
        let buttonLabel;
        if (method === 'email') {
            const email = juntaAuth.getEmail();
            if (email) {
                const atIdx = email.indexOf('@');
                const local = email.slice(0, atIdx);
                const domain = email.slice(atIdx);
                buttonLabel = (local.length > 8 ? local.slice(0, 8) + '…' : local) + domain;
            } else {
                buttonLabel = '✅ Sesión activa';
            }
        } else if (method === 'metamask') {
            buttonLabel = '🦊 MetaMask';
        } else {
            buttonLabel = '✅ Sesión activa';
        }
        if (connectWalletBtn) connectWalletBtn.textContent = buttonLabel;

        if (walletAddressSpan) {
            const displayName = juntaAuth.getDisplayName();
            walletAddressSpan.textContent = displayName || `${account.substring(0, 6)}...${account.substring(38)}`;
        }

        const displayName = document.getElementById('displayName');
        if (displayName) {
            displayName.textContent = `${account.substring(0, 6)}...${account.substring(38)}`;
        }

        const balances = await getBalances(account);

        if (walletBalanceSpan) {
            walletBalanceSpan.textContent = parseFloat(balances.usdc).toLocaleString('en-US', {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2
            });
        }

        if (walletEthSpan) {
            walletEthSpan.textContent = parseFloat(balances.eth).toFixed(4);
        }

        cargarHistorialYDevoluciones(account);
    }

    // ======================================================
    // EVENTOS
    // ======================================================
    connectWalletBtn?.addEventListener("click", () => {
        if (juntaAuth.isConnected()) {
            if (confirm("¿Deseas cerrar sesión?")) {
                juntaAuth.logout();
            }
        } else {
            juntaAuth.openLogin();
        }
    });

    crearJuntaBtn?.addEventListener("click", () => {
        const url = crearJuntaBtn.getAttribute('data-url');
        if (url) window.location.href = url;
    });

    juntaAuth.onAuthChange((address) => {
        updateWalletUI(address);
    });

    await juntaAuth.ready;

    if (juntaAuth.isConnected()) {
        updateWalletUI(juntaAuth.getAddress());
    }
});

document.getElementById('crear-junta-hero-btn')?.addEventListener('click', () => {
    const url = document.getElementById('crear-junta-hero-btn').getAttribute('data-url');
    if (url) window.location.href = url;
});
