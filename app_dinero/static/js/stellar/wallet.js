// app_dinero/static/js/stellar/wallet.js
// Adaptador de wallet para Stellar Soroban usando MetaMask (Stellar Snap)

(function () {
    const SNAP_ID = "npm:stellar-snap";
    let cachedAddress = localStorage.getItem("stellar_wallet_address") || null;

    function getProvider() {
        if (!window.ethereum) {
            throw new Error("MetaMask no está instalado en este navegador.");
        }
        return window.ethereum;
    }

    async function ensureSnapInstalled() {
        const provider = getProvider();
        const snaps = await provider.request({ method: "wallet_getSnaps" });
        if (!snaps || !snaps[SNAP_ID]) {
            await provider.request({
                method: "wallet_requestSnaps",
                params: { [SNAP_ID]: {} },
            });
        }
    }

    async function connect() {
        await ensureSnapInstalled();
        const provider = getProvider();
        const result = await provider.request({
            method: "wallet_invokeSnap",
            params: {
                snapId: SNAP_ID,
                request: {
                    method: "getAddress",
                    params: {
                        testnet: true,
                    },
                },
            },
        });

        const address = (result?.address || result || "").toString().trim().toUpperCase();
        if (!address.startsWith("G")) {
            throw new Error("No se pudo obtener una dirección Stellar (G...) desde MetaMask.");
        }

        cachedAddress = address;
        localStorage.setItem("stellar_wallet_address", address);
        window.dispatchEvent(new CustomEvent("stellar:connected", { detail: { address } }));
        return address;
    }

    function getAddress() {
        return cachedAddress ? cachedAddress.toUpperCase() : null;
    }

    async function signTransaction(xdr, networkPassphrase) {
        await ensureSnapInstalled();
        const provider = getProvider();
        const passphrase =
            networkPassphrase ||
            (window.STELLAR_CONFIG && window.STELLAR_CONFIG.networkPassphrase) ||
            "Test SDF Network ; September 2015";

        const result = await provider.request({
            method: "wallet_invokeSnap",
            params: {
                snapId: SNAP_ID,
                request: {
                    method: "signTransaction",
                    params: {
                        transaction: xdr,
                        testnet: passphrase.includes("Test SDF"),
                    },
                },
            },
        });

        return result?.signedTransaction || result?.signedXdr || result;
    }

    function disconnect() {
        cachedAddress = null;
        localStorage.removeItem("stellar_wallet_address");
        window.dispatchEvent(new CustomEvent("stellar:disconnected"));
    }

    window.StellarWallet = {
        connect,
        getAddress,
        signTransaction,
        disconnect,
    };
})();
