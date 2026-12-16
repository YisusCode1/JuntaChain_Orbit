// app_dinero/static/js/privy-auth.js
// Define window.juntaAuth: login con email + wallet embebida (Privy)

(async function () {
    const APP_ID = window.PRIVY_APP_ID;
    const CLIENT_ID = window.PRIVY_CLIENT_ID;

    if (!APP_ID || !CLIENT_ID) {
        console.error("Privy: faltan PRIVY_APP_ID o PRIVY_CLIENT_ID.");
        window.juntaAuth = {
            ready: Promise.resolve(),
            isConnected: () => false,
            getAddress: () => null,
            getProvider: () => null,
            getMethod: () => null,
            getEmail: () => null,
            getDisplayName: () => null,
            onAuthChange: () => {},
            openLogin: () => alert("Autenticación no configurada."),
            logout: () => {},
        };
        return;
    }

    const privy = new window.Privy({
        appId: APP_ID,
        clientId: CLIENT_ID,
        storage: new window.PrivyLocalStorage(),
    });

    let currentUser = null;
    let currentAddress = null;
    let ethersProvider = null;
    const listeners = [];

    function notifyChange(address) {
        listeners.forEach((cb) => cb(address));
    }

    // --- 1. Iframe seguro (maneja las llaves de la wallet embebida) ---
    const iframe = document.createElement("iframe");
    iframe.src = privy.embeddedWallet.getURL();
    iframe.style.display = "none";
    document.body.appendChild(iframe);

    privy.setMessagePoster(iframe.contentWindow);
    window.addEventListener("message", (e) => {
        if (e.source !== iframe.contentWindow) return;
        const data = typeof e.data === "string" ? JSON.parse(e.data) : e.data;
        privy.embeddedWallet.onMessage(data);
    });

    // --- 2. Modal simple de login (email + código) ---
    function buildModal() {
        const overlay = document.createElement("div");
        overlay.id = "privy-login-overlay";
        overlay.style.cssText =
            "display:none;position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:9999;align-items:center;justify-content:center;";
        overlay.innerHTML = `
            <div class="privy-modal-box">
                <h3>Ingresa con tu correo</h3>
                <div id="privy-step-email">
                    <input id="privy-email-input" type="email" placeholder="tucorreo@ejemplo.com">
                    <button id="privy-send-code">Enviar código</button>
                </div>
                <div id="privy-step-code" style="display:none;">
                    <input id="privy-code-input" type="text" placeholder="Código de 6 dígitos">
                    <button id="privy-verify-code">Verificar</button>
                </div>
                <p id="privy-login-error"></p>
                <button id="privy-close-modal">Cancelar</button>
            </div>
        `;
        document.body.appendChild(overlay);

        const emailInput = overlay.querySelector("#privy-email-input");
        const codeInput = overlay.querySelector("#privy-code-input");
        const errorEl = overlay.querySelector("#privy-login-error");
        let pendingEmail = "";

        overlay.querySelector("#privy-send-code").addEventListener("click", async () => {
            errorEl.textContent = "";
            const email = emailInput.value.trim();
            if (!email) return;
            try {
                await privy.auth.email.sendCode(email);
                pendingEmail = email;
                overlay.querySelector("#privy-step-email").style.display = "none";
                overlay.querySelector("#privy-step-code").style.display = "block";
            } catch (err) {
                errorEl.textContent = "No se pudo enviar el código. Intenta de nuevo.";
                console.error(err);
            }
        });

        overlay.querySelector("#privy-verify-code").addEventListener("click", async () => {
            errorEl.textContent = "";
            const code = codeInput.value.trim();
            if (!code) return;
            try {
                const session = await privy.auth.email.loginWithCode(pendingEmail, code);
                currentUser = session.user;
                await setupWallet();
                overlay.style.display = "none";
                notifyChange(currentAddress);
            } catch (err) {
                errorEl.textContent = "Código inválido o expirado.";
                console.error(err);
            }
        });

        overlay.querySelector("#privy-close-modal").addEventListener("click", () => {
            overlay.style.display = "none";
        });

        return overlay;
    }

    const modal = buildModal();

    // --- 3. Crear/obtener wallet embebida y su provider ---
    const BASE_SEPOLIA_CHAIN_ID = 84532;
    const BASE_SEPOLIA_CHAIN_ID_HEX = "0x14a34";

    async function setupWallet() {
        let wallet = window.getUserEmbeddedEthereumWallet(currentUser);
        if (!wallet) {
            const result = await privy.embeddedWallet.create({});
            currentUser = result.user;
            wallet = window.getUserEmbeddedEthereumWallet(currentUser);
        }
        const { entropyId, entropyIdVerifier } = window.getEntropyDetailsFromUser(currentUser);
        const eip1193Provider = await privy.embeddedWallet.getEthereumProvider({
            wallet,
            entropyId,
            entropyIdVerifier,
            chainId: BASE_SEPOLIA_CHAIN_ID,
        });

        try {
            await eip1193Provider.request({
                method: "wallet_switchEthereumChain",
                params: [{ chainId: BASE_SEPOLIA_CHAIN_ID_HEX }],
            });
        } catch (err) {
            console.warn("No se pudo cambiar a Base Sepolia automáticamente:", err);
        }

        ethersProvider = new ethers.BrowserProvider(eip1193Provider);
        currentAddress = wallet.address;
    }

    // --- 4. Restaurar sesión existente al cargar la página ---
    const readyPromise = (async () => {
        try {
            await privy.initialize();
            const { user } = await privy.user.get();
            if (user) {
                currentUser = user;
                await setupWallet();
                notifyChange(currentAddress);
            }
        } catch (err) {
            console.error("Privy: error al restaurar sesión", err);
        }
    })();

    // --- 5. API pública que espera index.js ---
    window.juntaAuth = {
        ready: readyPromise,
        isConnected: () => !!currentAddress,
        getAddress: () => currentAddress,
        getProvider: () => ethersProvider,
        getMethod: () => (currentUser ? "email" : null),
        getEmail: () => {
            if (!currentUser) return null;
            const emailAccount = (currentUser.linked_accounts || []).find(
                (a) => a.type === "email"
            );
            return emailAccount ? emailAccount.address : null;
        },
        getDisplayName: function () {
            return this.getEmail() || (currentAddress ? currentAddress.slice(0, 6) + "..." : null);
        },
        onAuthChange: (cb) => listeners.push(cb),
        openLogin: () => {
            modal.style.display = "flex";
        },
        logout: async () => {
            if (currentUser) {
                await privy.auth.logout({ userId: currentUser.id });
            }
            currentUser = null;
            currentAddress = null;
            ethersProvider = null;
            notifyChange(null);
        },
    };
})();