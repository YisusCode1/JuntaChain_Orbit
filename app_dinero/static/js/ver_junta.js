/**
 * ver_junta.js - Versión V2.9 (Final Unificada)
 * Sincronizada con Base Sepolia y Django API
 */

let provider, signer, userAddress;
let jd = null;

// ABI mínima necesaria para el Token USDC
const ABI_ERC20 = [
    "function approve(address spender, uint256 amount) public returns (bool)",
    "function allowance(address owner, address spender) public view returns (uint256)"
];

const ABI_ADMINPOOL = [
    "function depositarAporte(uint256 juntaId, uint256 amount) public",
    "function depositarColateral(uint256 juntaId, uint256 amount) public",
    "function payWinner(uint256 juntaId, address ganador, uint256 amount, uint8 mes) public"
];

// DIRECCIÓN DEL TOKEN USDC EN BASE SEPOLIA
const USDC_ADDRESS = "0x036CbD53842c5426634e7929541eC2318f3dCF7e";

document.addEventListener('DOMContentLoaded', async () => {
    // 1. Cargar datos del JSON de Django (CRÍTICO: Hacerlo primero)
    const scriptTag = document.getElementById('juntaDataJSON');
    if (!scriptTag) {
        console.error("No se encontró el JSON de la junta");
        return;
    }
    
    try {
        jd = JSON.parse(scriptTag.textContent);
        console.log("📦 Datos de la Junta cargados:", jd);

        // 2. Inicializar montos visuales
        // Asegúrate que esta función use 'jd.cantidad_aporte' y no 'mesParaBackend'
        actualizarMontosUI(jd);

        // 3. Gestión de Wallet
        if (window.ethereum) {
            provider = new ethers.BrowserProvider(window.ethereum);
            
            // Usamos un try-catch interno para la conexión inicial
            const accounts = await provider.listAccounts().catch(() => []);
            
            if (accounts.length > 0) {
                // En Ethers v6, accounts[0] es un objeto, necesitamos .address
                const address = accounts[0].address || accounts[0];
                await manejarConexionExitosa(address);
            } else {
                const walletLabel = document.getElementById('walletAddress');
                if (walletLabel) walletLabel.textContent = "Wallet Desconectada";
                prepararBotonParaConectar();
            }

            // Escuchar cambios de cuenta (Simplificado para evitar bugs de estado)
            window.ethereum.on('accountsChanged', () => location.reload());
            window.ethereum.on('chainChanged', () => location.reload());
        }
        
        // 4. Temporizador
        if (jd.estado !== "ABIERTA") {
            actualizarReloj(jd);
        }

    } catch (error) {
        console.error("Error en la inicialización:", error);
    }
});

/**
 * Función central de inicialización tras conectar wallet
 */
async function manejarConexionExitosa(address) {
    // 1. Validar que tengamos los datos de la junta (jd) antes de seguir
    if (!jd) {
        console.error("❌ Datos de la junta no cargados aún.");
        return;
    }

    userAddress = address.toLowerCase();
    signer = await provider.getSigner();
    
    // Actualizar badge visual
    const badge = document.getElementById('walletAddress');
    if (badge) {
        badge.textContent = userAddress.slice(0,6) + "..." + userAddress.slice(-4);
        badge.classList.add('connected');
    }

    console.log("✅ Sesión iniciada para:", userAddress);

    // 2. Panel Admin: Verificación estricta
    const adminPanel = document.getElementById('adminPanel');
    const esOrganizador = userAddress === jd.direccion_organizador.toLowerCase();

    if (adminPanel) {
        if (esOrganizador) {
            adminPanel.style.display = 'block';
            const btnLiquidar = document.getElementById('btnLiquidarRonda');
            if (btnLiquidar) {
                btnLiquidar.onclick = () => ejecutarLiquidacionManual(jd);
            }
        } else {
            adminPanel.style.display = 'none'; // Asegurar que se oculte si cambian de cuenta
        }
    }

    // 3. Renderizado de Interfaz
    // Aquí es donde probablemente estaba el ReferenceError si estas funciones 
    // intentaban usar variables de transacción fuera de su sitio.
    try {
        popularMeses(jd);
        validarInterfazSegunUsuario(jd);
    } catch (error) {
        console.error("Error al renderizar componentes de usuario:", error);
    }
}

function prepararBotonParaConectar() {
    const btn = document.getElementById("btnPagarColateral");
    if (btn) {
        btn.disabled = false;
        btn.textContent = "1. Conectar Wallet para Participar";
        btn.onclick = async () => {
            try {
                const accs = await window.ethereum.request({ method: 'eth_requestAccounts' });
                await manejarConexionExitosa(accs[0]);
            } catch (e) { console.error("Conexión rechazada"); }
        };
    }
}

function popularMeses(data) {
    const select = document.getElementById("selectMesParticipante");
    if (!select) return;

    const isOrg = userAddress === data.direccion_organizador.toLowerCase();
    const ocupados = data.meses_ocupados || [];
    const participanteMeses = data.participante_meses || {};
    const miMesYaElegido = participanteMeses[userAddress];

    // Caso A: Ya tiene turno asignado
    if (miMesYaElegido || isOrg) {
        const mesAsignado = miMesYaElegido || data.mes_ganador_organizador;
        select.innerHTML = `<option value="${mesAsignado}">Mes ${mesAsignado} (Asignado)</option>`;
        select.disabled = true;
        return;
    }

    // Caso B: Selección libre
    let html = '<option value="" selected disabled>Selecciona mes de cobro...</option>';
    for (let i = 1; i <= data.numero_participantes; i++) {
        const estaOcupado = (i === data.mes_ganador_organizador) || ocupados.includes(i);
        html += `<option value="${i}" ${estaOcupado ? 'disabled' : ''}>
            Mes ${i} ${estaOcupado ? '🔒 Ocupado' : '✨ Disponible'}
        </option>`;
    }
    select.innerHTML = html;
    select.disabled = false;
}

function actualizarMontosUI(data) {
    const elMontoPozo = document.getElementById("montoMostrado"); // El del encabezado (Pozo Neto)
    const elMontoInscripcion = document.getElementById("montoColateralInscripcion"); // El del panel de operaciones

    if (data) {
        // 1. Normalizar aporte base
        const aporteBase = parseFloat(data.cantidad_aporte.toString().replace(',', '.'));
        const n = data.numero_participantes;
        const pozoBruto = aporteBase * n;

        // 2. Calcular Pozo Neto Ganador (con descuento regresivo)
        const mesActual = parseInt(data.mes_actual) || 1;
        const tasaDescuento = Math.max(0, 0.054 - (0.006 * (mesActual - 1)));
        const pozoNetoGanador = pozoBruto * (1 - tasaDescuento);

        // 3. Calcular Colateral de Inscripción (101%)
        const colateral101 = pozoBruto * 1.01;

        // 4. Asignar a la UI
        // En el encabezado siempre mostramos cuánto se llevaría un ganador hoy
        if (elMontoPozo) {
            elMontoPozo.textContent = pozoNetoGanador.toFixed(2);
        }

        // En el botón de inscripción mostramos el 101% (106.05)
        if (elMontoInscripcion) {
            elMontoInscripcion.textContent = colateral101.toFixed(2);
        }
        
        // Opcional: Si tienes un detalle extra de texto
        const elDetalle = document.getElementById("detalleMontos");
        if (elDetalle) {
            const pagoIndividual = (aporteBase * 1.01).toFixed(2);
            elDetalle.innerHTML = `
                <small class="text-muted">
                    Pago mensual: ${pagoIndividual} USDC (inc. 1% comisión)<br>
                    Garantía total requerida: ${colateral101.toFixed(2)} USDC
                </small>
            `;
        }
    }
}

function validarInterfazSegunUsuario(data) {
    const btnAporte = document.getElementById("btnPagarAporte");
    const btnColateral = document.getElementById("btnPagarColateral");
    const msgEspera = document.getElementById("msgEspera");

    console.log("🔍 Estado junta:", data.estado);
    console.log("🔍 Mi wallet:", userAddress);
    console.log("🔍 Participantes:", data.participantes);

    const datosUsuario = (data.participantes || []).find(
        p => p.direccion.toLowerCase() === userAddress.toLowerCase()
    );
    
    console.log("🔍 Datos usuario:", datosUsuario);
    console.log("🔍 yaPagoColateral:", datosUsuario?.pago_colateral);

    const yaPagoColateral = datosUsuario?.pago_colateral || false;
    const yaPagoMes = datosUsuario?.pago_aporte_mes_actual || false;

    if (data.estado === "ABIERTA" && btnColateral) {
        if (yaPagoColateral) {
            btnColateral.disabled = true;
            btnColateral.style.backgroundColor = "#28a745";
            btnColateral.textContent = "✅ Ya estás Inscrito";
        } else {
            btnColateral.disabled = false;
            btnColateral.textContent = "Pagar Garantía e Inscribirse";
            btnColateral.onclick = () => ejecutarTransaccion("COLATERAL");
        }
    }

    if (data.estado === "ACTIVA" && btnAporte) {
        console.log("🔍 btnAporte encontrado:", btnAporte);
        if (yaPagoMes) {
            btnAporte.style.display = "none";
            if (msgEspera) msgEspera.style.display = "block";
        } else if (yaPagoColateral) {
            console.log("✅ Mostrando botón aporte");
            btnAporte.style.display = "block";
            btnAporte.disabled = false;
            btnAporte.onclick = () => ejecutarTransaccion("APORTE");
        } else {
            console.log("❌ No pagó colateral, no se muestra botón");
            if (msgEspera) {
                msgEspera.style.display = "block";
                msgEspera.className = "alert alert-danger";
                msgEspera.textContent = "❌ No participas en esta junta.";
            }
        }
    }
}

async function ejecutarTransaccion(tipo) {
    const resDiv = document.getElementById("resultado");
    const BASE_SEPOLIA_CHAIN_ID = "0x14a34";

    try {
        setBotonesCargando(true);
        const network = await provider.getNetwork();
        
        if (network.chainId !== BigInt(84532)) {
            await window.ethereum.request({
                method: 'wallet_switchEthereumChain',
                params: [{ chainId: BASE_SEPOLIA_CHAIN_ID }],
            });
        }

        const contractAdmin = new ethers.Contract(jd.contract_address, ABI_ADMINPOOL, signer);
        const contractUSDC = new ethers.Contract(USDC_ADDRESS, ABI_ERC20, signer);

        // 1. Preparar Monto Base (USDC 6 decimales)
        const cantidadAporteClean = jd.cantidad_aporte.toString().replace(',', '.');
        const aporte6 = ethers.parseUnits(cantidadAporteClean, 6);
        
        let montoFinalTransaccion;
        let mesParaBackend;

        if (tipo === "COLATERAL") {
            const selectMes = document.getElementById("selectMesParticipante");
            if (!selectMes.value) throw new Error("Selecciona un mes de cobro.");
            
            mesParaBackend = parseInt(selectMes.value);
            montoFinalTransaccion = (aporte6 * BigInt(jd.numero_participantes) * 101n) / 100n;
            
        } else {
            mesParaBackend = parseInt(jd.mes_actual);
            montoFinalTransaccion = (aporte6 * 101n) / 100n; 
        }

        // 2. Verificar Allowance
        resDiv.innerHTML = `<div class='alert alert-info'>🔍 Verificando permiso de USDC...</div>`;
        const allowance = await contractUSDC.allowance(userAddress, jd.contract_address);

        if (allowance < montoFinalTransaccion) {
            resDiv.innerHTML = `<div class='alert alert-warning'>✍️ Por favor, aprueba el uso de USDC...</div>`;
            const txApprove = await contractUSDC.approve(jd.contract_address, montoFinalTransaccion);
            await txApprove.wait();
        }

        // 3. Ejecutar en Blockchain
        resDiv.innerHTML = `<div class='alert alert-info'>🚀 Firmando depósito de ${tipo}...</div>`;
        let tx = (tipo === "COLATERAL") 
            ? await contractAdmin.depositarColateral(BigInt(jd.id), montoFinalTransaccion)
            : await contractAdmin.depositarAporte(BigInt(jd.id), montoFinalTransaccion);

        resDiv.innerHTML = `<div class='alert alert-warning'>⛏️ Procesando en Base Sepolia...</div>`;
        const receipt = await tx.wait();

        // 4. ✅ Sincronizar con Django y manejar respuesta
        resDiv.innerHTML = `<div class='alert alert-info'>📡 Sincronizando...</div>`;
        const urlApi = (tipo === "COLATERAL") 
            ? "/api/confirmar_pago_colateral/" 
            : "/api/confirmar_pago_aporte/";
        
        const djangoResponse = await fetch(urlApi, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": document.querySelector('[name=csrfmiddlewaretoken]')?.value
            },
            body: JSON.stringify({
                junta_id: jd.id,
                wallet: userAddress,
                tx_hash: receipt.hash,
                mes_elegido: mesParaBackend,
                monto_pagado: montoFinalTransaccion.toString()
            })
        });

        const djangoData = await djangoResponse.json();

        // ✅ Si Django dice que ya pagó, sincronizamos y mostramos advertencia
        if (djangoData.status === "error" && djangoData.message.includes("Ya")) {
            resDiv.innerHTML = `<div class='alert alert-warning'>⚠️ ${djangoData.message}</div>`;
            setTimeout(() => location.reload(), 2000);
            return;
        }

        // ✅ Pago confirmado correctamente
        if (djangoData.status === "ok") {
            resDiv.innerHTML = `<div class='alert alert-success'>✅ ¡Pago confirmado exitosamente!</div>`;
            setTimeout(() => location.reload(), 1500);
        } else {
            // ✅ Otro error de Django — no recargar, mostrar error
            resDiv.innerHTML = `<div class='alert alert-danger'>❌ Error: ${djangoData.message}</div>`;
            setBotonesCargando(false);
        }

    } catch (err) {
        console.error("Error:", err);
        let mensajeError = err.reason || err.message;
        if (err.code === "ACTION_REJECTED") mensajeError = "Transacción cancelada.";
        resDiv.innerHTML = `<div class='alert alert-danger'>❌ ${mensajeError}</div>`;
        setBotonesCargando(false);
    }
}

function setBotonesCargando(estado) {
    const b1 = document.getElementById("btnPagarAporte");
    const b2 = document.getElementById("btnPagarColateral");
    if(b1) b1.disabled = estado;
    if(b2) b2.disabled = estado;
}

function actualizarReloj(jd) {
    const timerSpan = document.getElementById("timerRonda");
    if (!timerSpan) return;

    // Si la junta ya terminó, no iniciamos el contador
    if (jd.estado === "TERMINADA" || jd.estado === "FINALIZADA") {
        timerSpan.innerHTML = "<b>FINALIZADA</b>";
        return;
    }

    // Definir duración según estado
    const duracionMs = (jd.estado === "DESCANSO") ? (5 * 60 * 1000) : (15 * 60 * 1000);
    const inicio = new Date(jd.fecha_inicio_activa).getTime();
    const finEvento = inicio + duracionMs;

    const intervalo = setInterval(() => {
        const ahora = new Date().getTime();
        const dist = finEvento - ahora;

        // Si el tiempo se agotó
        if (dist <= 0) {
            clearInterval(intervalo);
            timerSpan.innerHTML = "<b>EXPIRADO</b>";
            
            // --- PROTECCIÓN CONTRA BUCLE INFINITO ---
            const llaveStorage = 'last_reload_' + jd.codigo;
            const ultimaRecarga = sessionStorage.getItem(llaveStorage);
            const ahoraMs = Date.now();

            // Solo recarga si nunca se ha recargado O si pasaron más de 15 segundos
            if (!ultimaRecarga || (ahoraMs - parseInt(ultimaRecarga) > 15000)) {
                sessionStorage.setItem(llaveStorage, ahoraMs);
                console.log("⏱️ Tiempo agotado. Recargando para actualizar estado...");
                location.reload();
            } else {
                console.warn("⚠️ Recarga bloqueada para evitar bucle. Esperando actualización del servidor.");
                timerSpan.innerHTML = "<b>ESPERANDO SERVIDOR...</b>";
            }
            return;
        }

        // Cálculo de minutos y segundos
        const m = Math.floor((dist % (1000 * 60 * 60)) / (1000 * 60));
        const s = Math.floor((dist % (1000 * 60)) / 1000);
        
        timerSpan.innerHTML = `<b>${m}:${s.toString().padStart(2, '0')}</b>`;
    }, 1000);
}

async function ejecutarLiquidacionManual(jd) {
    if(!confirm("¿Deseas procesar la liquidación ahora?")) return;
    const btn = document.getElementById('btnLiquidarRonda');
    btn.disabled = true;
    try {
        const response = await fetch(`/api/liquidar_ronda/${jd.codigo}/`, {
            method: 'POST',
            headers: { 
                'Content-Type': 'application/json',
                'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]').value 
            }
        });
        const data = await response.json();
        if (data.status === 'ok') { alert("✅ Éxito"); location.reload(); }
        else { alert("❌ " + data.message); }
    } catch (err) { alert("Error de servidor"); }
    finally { btn.disabled = false; }
}








