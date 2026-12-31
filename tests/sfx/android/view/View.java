package android.view;

import android.content.Context;

public class View {
    public interface OnClickListener {
        void onClick(View v);
    }

    public Context getContext() {
        return null;
    }

    public void setSoundEffectsEnabled(boolean yes) {}

    public void setOnClickListener(OnClickListener l) {}
}
