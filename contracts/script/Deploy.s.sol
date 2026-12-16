// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Script.sol";
import "../src/AdminPoolV2_5.sol";

contract DeployScript is Script {
    address constant USDC_BASE_SEPOLIA = 0x036CbD53842c5426634e7929541eC2318f3dCF7e;

    function run() external {
        uint256 deployerPrivateKey = vm.envUint("ADMIN_PRIVATE_KEY");
        address adminAddress = vm.addr(deployerPrivateKey);

        vm.startBroadcast(deployerPrivateKey);

        AdminPoolV2_5 pool = new AdminPoolV2_5(adminAddress, USDC_BASE_SEPOLIA);

        vm.stopBroadcast();

        console.log("AdminPoolV2_5 desplegado en:", address(pool));
        console.log("Admin:", adminAddress);
        console.log("USDC:", USDC_BASE_SEPOLIA);
    }
}
