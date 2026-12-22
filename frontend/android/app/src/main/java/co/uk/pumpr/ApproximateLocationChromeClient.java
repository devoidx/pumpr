package co.uk.pumpr;

import android.Manifest;
import android.content.pm.PackageManager;
import android.webkit.GeolocationPermissions;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.core.content.ContextCompat;
import com.getcapacitor.Bridge;
import com.getcapacitor.BridgeWebChromeClient;

/**
 * Answers the website's location requests using approximate location only.
 *
 * Google Play requires a declaration for ACCESS_FINE_LOCATION, so the manifest asks only for
 * ACCESS_COARSE_LOCATION. Capacitor's own handler always requests both, and on Android 11 and
 * older it refuses the website unless both are granted, which would break "Use my location".
 */
public class ApproximateLocationChromeClient extends BridgeWebChromeClient {

    private final Bridge bridge;
    private final ActivityResultLauncher<String> locationLauncher;
    private String pendingOrigin;
    private GeolocationPermissions.Callback pendingCallback;

    public ApproximateLocationChromeClient(Bridge bridge) {
        super(bridge);
        this.bridge = bridge;
        locationLauncher = bridge.registerForActivityResult(new ActivityResultContracts.RequestPermission(), this::answerPending);
    }

    @Override
    public void onGeolocationPermissionsShowPrompt(String origin, GeolocationPermissions.Callback callback) {
        int status = ContextCompat.checkSelfPermission(bridge.getContext(), Manifest.permission.ACCESS_COARSE_LOCATION);
        if (status == PackageManager.PERMISSION_GRANTED) {
            callback.invoke(origin, true, false);
            return;
        }
        pendingOrigin = origin;
        pendingCallback = callback;
        locationLauncher.launch(Manifest.permission.ACCESS_COARSE_LOCATION);
    }

    private void answerPending(boolean granted) {
        if (pendingCallback == null) return;
        GeolocationPermissions.Callback callback = pendingCallback;
        pendingCallback = null;
        callback.invoke(pendingOrigin, granted, false);
    }
}
