package io.github.annusdpscpu.ontdashboard;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Receives the one-shot restart-ready alarm and posts the notification. */
public final class RestartNotificationReceiver extends BroadcastReceiver {

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null
                || !RestartNotifier.ACTION_RESTART_READY.equals(intent.getAction())) {
            return;
        }
        RestartNotifier.post(context);
    }
}
