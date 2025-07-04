import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from fraud_engine import score_transactions

st.set_page_config(page_title="💳 Credit Card Fraud Simulator", layout="wide")

st.title("💳 Credit Card Fraud Detection Simulator")

uploaded_file = st.file_uploader("📂 Upload the Kaggle creditcard.csv file", type=["csv"])

if uploaded_file:
    df = pd.read_csv(uploaded_file)

    # Checkbox to toggle ML
    use_ml = st.checkbox("🔀 Use Logistic Regression Model for Fraud Detection", value=False)

    # Slider appears only if ML is selected
    threshold = 0.5
    if use_ml:
        threshold = st.slider("📉 Adjust ML Prediction Threshold", 0.01, 1.0, 0.5, 0.01)

    # Run scoring
 
    df, cm = score_transactions(df, use_ml=use_ml, threshold=threshold)

    # Show main table
    st.subheader("📋 Sample Transactions with Fraud Status")
    sorted_df = df.sort_values(by="predicted_fraud", ascending=False).reset_index(drop=True)
    st.dataframe(sorted_df.head(500))  # Show only 500 for performance

    # Show frauds
    st.subheader("🚨 Highlight: FRAUDULENT Transactions")
    frauds = df[df["predicted_fraud"] == 1].reset_index(drop=True)
    st.write(f"🔴 Total Fraudulent Records: {len(frauds)}")
    st.dataframe(frauds.head(200))  # Limit to 200 frauds

    # Log-scaled class distribution
    st.subheader("📊 Class Distribution (Log Scale)")
    fig, ax = plt.subplots()
    sns.countplot(data=df, x="fraud_status", palette={"🔴 FRAUD": "red", "🟢 LEGIT": "green"}, ax=ax)
    ax.set_title("Legit vs Fraud Count (Log Scale)")
    ax.set_yscale("log")
    st.pyplot(fig)

    # Pie chart
    st.subheader("🧁 Class Proportion (Pie Chart)")
    pie_data = df['fraud_status'].value_counts()
    fig2, ax2 = plt.subplots()
    ax2.pie(pie_data, labels=pie_data.index, autopct='%1.2f%%', colors=["green", "red"], startangle=90)
    ax2.axis('equal')
    st.pyplot(fig2)

    # Confusion matrix if ML is used
    if use_ml and cm is not None:
        st.subheader("📊 Confusion Matrix")
        cm_df = pd.DataFrame(cm, index=["Actual Legit", "Actual Fraud"], columns=["Predicted Legit", "Predicted Fraud"])
        st.write(cm_df)

        fig_cm, ax_cm = plt.subplots()
        sns.heatmap(cm_df, annot=True, fmt='d', cmap="YlGnBu", cbar=False, ax=ax_cm)
        ax_cm.set_title("Confusion Matrix")
        st.pyplot(fig_cm)

    # Download frauds
    st.subheader("📦 Download")
    st.download_button(
        "⬇️ Download Only Fraud Transactions",
        frauds.to_csv(index=False),
        file_name="flagged_frauds.csv",
        mime="text/csv"
    )

else:
    st.info("Please upload the `creditcard.csv` file from Kaggle to begin.")
