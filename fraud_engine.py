import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import confusion_matrix

def score_transactions(df, use_ml=False, threshold=0.5):
    if not use_ml:
        df['predicted_fraud'] = df['Class']
        df['fraud_status'] = df['Class'].apply(lambda x: '🔴 FRAUD' if x == 1 else '🟢 LEGIT')
        return df, None

    X = df.drop(columns=['Class', 'Time'])
    y = df['Class']

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    X_train, X_test, y_train, y_test = train_test_split(X_scaled, y, test_size=0.3, random_state=42, stratify=y)

    model = LogisticRegression(max_iter=1000, class_weight="balanced")
    model.fit(X_train, y_train)

    y_proba = model.predict_proba(X_scaled)[:, 1]
    y_pred = (y_proba >= threshold).astype(int)

    df['predicted_fraud'] = y_pred
    df['fraud_status'] = df['predicted_fraud'].apply(lambda x: '🔴 FRAUD' if x == 1 else '🟢 LEGIT')

    cm = confusion_matrix(y, y_pred)
    return df, cm
