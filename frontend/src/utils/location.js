// Android's approximate location reports about 2,000m; GPS and Wi-Fi are normally well under 1,000m
const APPROXIMATE_ACCURACY_M = 1000

export function isApproximate(location) {
  return location?.accuracy > APPROXIMATE_ACCURACY_M
}
