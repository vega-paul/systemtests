// SPDX-License-Identifier: MIT
pragma solidity 0.8.8;

contract TestOracle {
    uint256 private price;
    bool private terminated;

    constructor(uint256 _initialPrice) {
        price = _initialPrice;
        terminated = false;
    }

    function echo(uint256 input) public pure returns (uint256) {
        return input;
    }

    function getPrice() public view returns (uint256) {
        return price;
    }

    function setPrice(uint256 _newPrice) public {
        price = _newPrice;
    }

    function isTerminated() public view returns (bool) {
        return terminated;
    }

    function setTerminated(bool newTerminated) public {
        terminated = newTerminated;
    }

    function setPriceAndTerminate(uint256 _newPrice) public {
        price = _newPrice;
        terminated = true;
    }
}
