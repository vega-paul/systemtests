// SPDX-License-Identifier: MIT
pragma solidity 0.8.8;

contract TestOracle {
    uint256 private price;

    constructor(uint256 _initialPrice) {
        price = _initialPrice;
    }

    function getPrice() public view returns (uint256) {
        return price;
    }

    function setPrice(uint256 _newPrice) public {
        price = _newPrice;
    }
}