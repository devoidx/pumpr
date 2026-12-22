package co.uk.pumpr;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // bridge is null when the device has no usable WebView
        if (bridge != null) {
            bridge.getWebView().setWebChromeClient(new ApproximateLocationChromeClient(bridge));
        }
    }
}
