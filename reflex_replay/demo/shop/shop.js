// The demo's shop: a few products, a cart in localStorage, nothing else.
const PRODUCTS = [["Gaming Mouse", 49.0], ["Office Mouse", 12.0], ["Travel Mouse", 8.99], ["Wireless Mouse", 15.5],
  ["Gaming Keyboard", 89.0], ["Compact Keyboard", 22.75], ["Office Keyboard", 24.0], ["Silent Keyboard", 34.5],
  ["USB Cable", 5.25], ["HDMI Cable", 7.9], ["Audio Cable", 4.8]];
const cart = () => JSON.parse(localStorage.getItem("cart") || "[]");
const save = (c) => localStorage.setItem("cart", JSON.stringify(c));
const money = (x) => "$" + x.toFixed(2);
const cartLink = () => { document.getElementById("cartlink").textContent = `Cart (${cart().length})`; };
