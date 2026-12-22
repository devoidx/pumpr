// Open the sign-in or sign-up window from anywhere. NavAuthSection listens for these.
export const openLogin = () => window.dispatchEvent(new CustomEvent('pumpr:open-login'))
export const openRegister = () => window.dispatchEvent(new CustomEvent('pumpr:open-register'))
